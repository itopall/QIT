"""Milestone M3 / Task 1B Pilot: Guarded Subprocess Isolation & Resource Enforcement Boundary.

Enforces strict execution limits for Task 1B Pilot:
- Fixture/Run timeout: Monotonic wall-clock ceiling 30.0s per run.
- Campaign watchdog: Cumulative wall-clock ceiling 180.0s total.
- Memory hard ceiling: 1024 MiB physical RAM (via Linux cgroup v2 memory.max).
- Physical RSS sampling: via /proc/<pid>/statm (explicitly distinguishing physical RSS from RLIMIT_AS).
- Subprocess isolation: Dedicated process group via os.setpgrp() and reliable termination via os.killpg(SIGKILL).
- Startup barrier: Worker blocked until cgroup configuration and attachment verified.
- Fail-closed terminal statuses:
    TIMEOUT
    WATCHDOG_EXCEEDED
    MEMORY_LIMIT_EXCEEDED
    WORKER_TERMINATED
    RESOURCE_MONITOR_ERROR
- Immediate SIGKILL to entire process group upon limit violation.
- Full process reaping (zero zombie or orphaned processes).
- Fail-closed requirement: RLIMIT_AS is NOT treated as a physical RSS limit.
  If proper cgroup v2 control is unavailable, real execution must fail closed and be blocked.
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

DEFAULT_RUN_TIMEOUT_SEC: float = 30.0
DEFAULT_TOTAL_WATCHDOG_SEC: float = 180.0
DEFAULT_MAX_RSS_BYTES: int = 1024 * 1024 * 1024  # 1 GiB (1,073,741,824 bytes)
DEFAULT_POLL_INTERVAL_SEC: float = 0.005  # 5 ms


class ResourceLimitError(RuntimeError):
    """Base class for all pilot resource guard violations."""

    terminal_status: str = "FAILED"

    def __init__(self, message: str, terminal_status: str | None = None):
        super().__init__(message)
        if terminal_status:
            self.terminal_status = terminal_status


class TimeoutError(ResourceLimitError):
    """Raised when an individual run exceeds the per-run wall-clock limit (30s)."""

    terminal_status: str = "TIMEOUT"


class WatchdogTimeoutError(ResourceLimitError):
    """Raised when the cumulative campaign runtime exceeds the total watchdog limit (180s)."""

    terminal_status: str = "WATCHDOG_EXCEEDED"


class MemoryLimitExceededError(ResourceLimitError):
    """Raised when worker physical RSS or cgroup memory.max exceeds 1 GiB."""

    terminal_status: str = "MEMORY_LIMIT_EXCEEDED"


class WorkerTerminatedError(ResourceLimitError):
    """Raised when worker process exits abnormally or is killed unexpectedly."""

    terminal_status: str = "WORKER_TERMINATED"


class ResourceMonitorError(ResourceLimitError):
    """Raised when supervisor monitoring or cgroup v2 setup fails."""

    terminal_status: str = "RESOURCE_MONITOR_ERROR"


def kill_process_group(pid: int) -> None:
    """Terminate the process group with SIGKILL and reap to prevent zombies.

    Note: signal.alarm() alone is NOT relied upon for C++ / OpenMP subprocess termination.
    """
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


def get_process_rss_bytes(pid: int) -> int:
    """Read physical RSS in bytes from /proc/<pid>/statm.

    Field 1 is resident set size in pages. RLIMIT_AS is NOT used.
    """
    statm_path = Path(f"/proc/{pid}/statm")
    if not statm_path.exists():
        return 0
    try:
        content = statm_path.read_text().strip()
        parts = content.split()
        if len(parts) >= 2:
            pages = int(parts[1])
            page_size = os.sysconf("SC_PAGE_SIZE")
            return pages * page_size
    except Exception:
        return 0
    return 0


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
        """Locate writable delegated cgroup directory with memory controller enabled."""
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
                "Cgroup v2 hard limit setup failed: no writable delegated cgroup subtree found with memory controller. "
                "RLIMIT_AS cannot substitute for physical RSS control; execution blocked.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )

        worker_dir = root / f"qit_m3_pilot_{uuid.uuid4().hex[:12]}"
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
    """Read-only inspection of host cgroup v2 and user delegation environment."""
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


class CampaignWatchdog:
    """Monitors total cumulative campaign runtime across runs (180.0s hard ceiling)."""

    def __init__(self, total_watchdog_sec: float = DEFAULT_TOTAL_WATCHDOG_SEC):
        self.total_watchdog_sec = total_watchdog_sec
        self.start_time: float | None = None

    def start(self) -> None:
        if self.start_time is None:
            self.start_time = time.monotonic()

    def elapsed(self) -> float:
        if self.start_time is None:
            return 0.0
        return time.monotonic() - self.start_time

    def remaining(self) -> float:
        return max(0.0, self.total_watchdog_sec - self.elapsed())

    def check(self) -> None:
        if self.elapsed() > self.total_watchdog_sec:
            raise WatchdogTimeoutError(
                f"Campaign watchdog ceiling exceeded: {self.elapsed():.3f}s > {self.total_watchdog_sec:.1f}s.",
                terminal_status="WATCHDOG_EXCEEDED",
            )


def run_guarded_computation(
    target_fn: Callable[..., Any],
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    *,
    timeout_sec: float = DEFAULT_RUN_TIMEOUT_SEC,
    watchdog: CampaignWatchdog | None = None,
    max_rss_bytes: int = DEFAULT_MAX_RSS_BYTES,
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    enforce_cgroup: bool = True,
    cgroup_manager: CgroupV2Manager | None = None,
) -> dict[str, Any]:
    """Execute target computation inside an isolated, resource-monitored subprocess.

    Guarantees:
    - Dedicated process group (os.setpgrp)
    - Reliable termination via os.killpg(SIGKILL)
    - Full process reaping (zero zombies)
    - Startup barrier pipe synchronization
    - Cgroup v2 memory.max (1024 MiB) hard limit enforcement
    - Physical RSS polling via /proc/<pid>/statm
    - Per-run timeout (30.0s) and Campaign watchdog (180.0s)
    - Zero credit refund or retry on terminal failure
    """
    kwargs = kwargs or {}

    # If watchdog provided, start and check remaining
    if watchdog is not None:
        watchdog.start()
        watchdog.check()
        effective_timeout = min(timeout_sec, watchdog.remaining())
    else:
        effective_timeout = timeout_sec

    # Check cgroup availability if required
    mgr = cgroup_manager or CgroupV2Manager()
    if enforce_cgroup:
        delegated = mgr.discover_delegated_root()
        if delegated is None or not delegated.exists():
            raise ResourceMonitorError(
                "Cgroup v2 hard limit guard cannot be applied; no writable delegated cgroup subtree with memory controller found. "
                "RLIMIT_AS cannot substitute for physical RSS control; execution blocked.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )

    read_fd, write_fd = os.pipe()
    barrier_read_fd, barrier_write_fd = os.pipe()

    pid = os.fork()

    if pid == 0:
        # --- CHILD WORKER PROCESS ---
        try:
            os.close(read_fd)
            os.close(barrier_write_fd)
            # Create independent process group
            os.setpgrp()

            # Wait on startup barrier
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
                try:
                    err_payload = pickle.dumps(
                        {
                            "status": "FATAL",
                            "msg": f"Startup barrier failed: received {barrier_byte!r}, expected b'1'",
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

            # Execute target payload
            try:
                res = target_fn(*args, **kwargs)
                payload = {"status": "SUCCESS", "result": res}
            except BaseException as exc:
                payload = {"status": "EXCEPTION", "exc": exc}

            serialized = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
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

    # --- PARENT SUPERVISOR PROCESS ---
    os.close(write_fd)
    os.close(barrier_read_fd)

    worker_cgroup_dir = None
    if enforce_cgroup:
        try:
            worker_cgroup_dir = mgr.create_worker_cgroup(pid, max_bytes=max_rss_bytes)
        except Exception:
            try:
                os.close(barrier_write_fd)
            except Exception:
                pass
            try:
                os.close(read_fd)
            except Exception:
                pass
            kill_process_group(pid)
            raise

    # Release startup barrier
    try:
        os.write(barrier_write_fd, b"1")
    except Exception as exc:
        try:
            os.close(read_fd)
        except Exception:
            pass
        kill_process_group(pid)
        if worker_cgroup_dir:
            mgr.cleanup_worker_cgroup(worker_cgroup_dir)
        raise ResourceMonitorError(
            f"Failed to release startup barrier: {exc}",
            terminal_status="RESOURCE_MONITOR_ERROR",
        ) from exc
    finally:
        try:
            os.close(barrier_write_fd)
        except Exception:
            pass

    # Supervision loop
    start_time = time.monotonic()
    peak_rss = 0
    received_bytes = bytearray()
    child_exited = False
    child_exit_status: int | None = None
    timed_out = False
    watchdog_timed_out = False
    memory_exceeded = False
    memory_error_msg = ""

    try:
        while True:
            now = time.monotonic()
            elapsed_run = now - start_time

            # Reap a child that has already terminated before assigning a timeout.
            # A fatal signal may leave the result pipe readable only after the
            # kernel has finished crash handling; the exit status is authoritative.
            try:
                wait_pid, status = os.waitpid(pid, os.WNOHANG)
                if wait_pid == pid:
                    child_exited = True
                    child_exit_status = status
                    while select.select([read_fd], [], [], 0)[0]:
                        chunk = os.read(read_fd, 65536)
                        if not chunk:
                            break
                        received_bytes.extend(chunk)
                    break
            except ChildProcessError:
                child_exited = True
                break

            # 1. Check per-run timeout
            if elapsed_run > timeout_sec:
                timed_out = True
                break

            # 2. Check campaign watchdog
            if watchdog is not None and watchdog.elapsed() > watchdog.total_watchdog_sec:
                watchdog_timed_out = True
                break

            # 3. Check physical RSS via /proc/<pid>/statm
            current_rss = get_process_rss_bytes(pid)
            if current_rss > peak_rss:
                peak_rss = current_rss
            if peak_rss > max_rss_bytes:
                memory_exceeded = True
                memory_error_msg = (
                    f"Physical RSS limit exceeded: {peak_rss / (1024 * 1024):.2f} MiB > "
                    f"{max_rss_bytes / (1024 * 1024):.2f} MiB ceiling."
                )
                break

            # 4. Check cgroup memory events
            if worker_cgroup_dir:
                events = mgr.check_memory_events(worker_cgroup_dir)
                if events.get("oom", 0) > 0 or events.get("oom_kill", 0) > 0:
                    memory_exceeded = True
                    memory_error_msg = (
                        f"Linux cgroup v2 OOM limit triggered (oom={events.get('oom', 0)}, "
                        f"oom_kill={events.get('oom_kill', 0)})."
                    )
                    break

            # 5. Non-blocking read from pipe
            rlist, _, _ = select.select([read_fd], [], [], poll_interval_sec)
            if rlist:
                try:
                    chunk = os.read(read_fd, 65536)
                    if chunk:
                        received_bytes.extend(chunk)
                    else:
                        # EOF from child
                        child_exited = True
                        break
                except (BlockingIOError, InterruptedError):
                    continue

            # Check if process is still alive
            try:
                wait_pid, status = os.waitpid(pid, os.WNOHANG)
                if wait_pid == pid:
                    child_exited = True
                    child_exit_status = status
                    # Drain remaining bytes
                    while True:
                        try:
                            chunk = os.read(read_fd, 65536)
                            if not chunk:
                                break
                            received_bytes.extend(chunk)
                        except Exception:
                            break
                    break
            except ChildProcessError:
                child_exited = True
                break

        # Violations handling
        if timed_out:
            kill_process_group(pid)
            raise TimeoutError(
                f"Per-run wall-clock timeout exceeded: {elapsed_run:.3f}s > {timeout_sec:.1f}s ceiling.",
                terminal_status="TIMEOUT",
            )

        if watchdog_timed_out:
            kill_process_group(pid)
            raise WatchdogTimeoutError(
                f"Campaign watchdog ceiling exceeded: {watchdog.elapsed():.3f}s > {watchdog.total_watchdog_sec:.1f}s.",
                terminal_status="WATCHDOG_EXCEEDED",
            )

        if memory_exceeded:
            kill_process_group(pid)
            raise MemoryLimitExceededError(memory_error_msg, terminal_status="MEMORY_LIMIT_EXCEEDED")

        # Process exit status verification
        if child_exit_status is None:
            try:
                wait_pid, status = os.waitpid(pid, 0)
                if wait_pid == pid:
                    child_exit_status = status
            except ChildProcessError:
                pass

        if child_exit_status is not None:
            if os.WIFSIGNALED(child_exit_status):
                sig = os.WTERMSIG(child_exit_status)
                try:
                    sig_name = signal.Signals(sig).name
                except ValueError:
                    sig_name = f"SIG_{sig}"

                # Distinguish critical crash signals
                if sig == signal.SIGSEGV:
                    term_status = "WORKER_CRASHED_SIGSEGV"
                elif sig == signal.SIGBUS:
                    term_status = "WORKER_CRASHED_SIGBUS"
                elif sig == signal.SIGABRT:
                    term_status = "WORKER_CRASHED_SIGABRT"
                elif sig == signal.SIGFPE:
                    term_status = "WORKER_CRASHED_SIGFPE"
                elif sig == signal.SIGILL:
                    term_status = "WORKER_CRASHED_SIGILL"
                else:
                    term_status = "WORKER_TERMINATED"

                raise WorkerTerminatedError(
                    f"Worker process killed by signal {sig} ({sig_name}).",
                    terminal_status=term_status,
                )

            if os.WIFEXITED(child_exit_status):
                code = os.WEXITSTATUS(child_exit_status)
                if code != 0 and not received_bytes:
                    raise WorkerTerminatedError(
                        f"Worker process exited abnormally with code {code}.",
                        terminal_status="WORKER_TERMINATED",
                    )

    finally:
        try:
            os.close(read_fd)
        except Exception:
            pass
        if worker_cgroup_dir:
            mgr.cleanup_worker_cgroup(worker_cgroup_dir)

    total_wall_time = time.monotonic() - start_time

    if not received_bytes:
        raise WorkerTerminatedError(
            "Worker process exited without returning results (empty pipe).",
            terminal_status="WORKER_TERMINATED",
        )

    try:
        unpickled = pickle.loads(received_bytes)
    except Exception as exc:
        raise WorkerTerminatedError(
            f"Failed to deserialize worker payload: {exc}",
            terminal_status="WORKER_TERMINATED",
        ) from exc

    if not isinstance(unpickled, dict) or "status" not in unpickled:
        raise WorkerTerminatedError(
            f"Malformed worker payload structure: {unpickled!r}",
            terminal_status="WORKER_TERMINATED",
        )

    if unpickled["status"] == "FATAL":
        raise WorkerTerminatedError(
            f"Worker fatal error: {unpickled.get('msg', 'unknown')}",
            terminal_status="WORKER_TERMINATED",
        )

    if unpickled["status"] == "EXCEPTION":
        exc = unpickled.get("exc")
        if isinstance(exc, BaseException):
            raise exc
        raise WorkerTerminatedError(f"Worker raised exception: {exc}", terminal_status="WORKER_TERMINATED")

    return {
        "result": unpickled.get("result"),
        "wall_time_sec": total_wall_time,
        "peak_rss_bytes": peak_rss,
        "peak_rss_kib": peak_rss // 1024,
        "exit_code": os.WEXITSTATUS(child_exit_status) if child_exit_status is not None and os.WIFEXITED(child_exit_status) else None,
        "termination_signal": os.WTERMSIG(child_exit_status) if child_exit_status is not None and os.WIFSIGNALED(child_exit_status) else None,
        "terminal_status": "COMPLETED",
    }
