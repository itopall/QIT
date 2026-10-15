"""Task 31D: Guarded Process Isolation and Resource Enforcement Boundary.

Enforces strict execution limits for Task 31D computations:
- Wall-clock timeout: 30.0 seconds (supervision via time.monotonic).
- Physical RSS ceiling: 1024 MiB (supervision via /proc/<pid>/statm physical page polling).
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
import select
import signal
import sys
import time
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
        # Reap child process
        os.waitpid(pid, 0)
    except (ChildProcessError, ProcessLookupError):
        pass


def run_guarded_computation(
    target_fn: Callable[..., Any],
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    *,
    timeout_sec: float = DEFAULT_TIMEOUT_SEC,
    max_rss_bytes: int = DEFAULT_MAX_RSS_BYTES,
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
) -> dict[str, Any]:
    """Execute target computation inside an isolated, resource-monitored subprocess.

    Guarantees:
    - Child process runs in an isolated process group (os.setpgrp).
    - Monotonic clock enforces wall-clock limit (default 30.0s).
    - Supervisor polls /proc/<pid>/statm physical resident set size against max_rss_bytes (default 1024 MiB).
    - Upon violation, entire process group is killed via SIGKILL without refund.
    - Captures and re-raises child exceptions with appropriate terminal statuses.
    - Measures exact wall-clock time and peak physical RSS (in KiB).
    """
    kwargs = kwargs or {}
    read_fd, write_fd = os.pipe()

    pid = os.fork()

    if pid == 0:
        # --- CHILD PROCESS ---
        try:
            os.close(read_fd)
            # Create independent process group
            os.setpgrp()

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
            try:
                os.close(read_fd)
            except Exception:
                pass
            raise TimeoutError(
                f"Guarded execution timed out: {elapsed:.3f}s exceeded limit of {timeout_sec:.2f}s.",
                terminal_status="TIMEOUT",
            )

        # 2. Memory (Physical RSS) check via /proc/<pid>/statm
        try:
            with open(statm_path, "r") as f:
                parts = f.read().split()
                if len(parts) >= 2:
                    current_rss = int(parts[1]) * page_size
                    if current_rss > peak_rss_bytes:
                        peak_rss_bytes = current_rss
                    if current_rss > max_rss_bytes:
                        _kill_process_group(pid)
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
            # Process exited or died
            pass
        except MemoryLimitExceededError:
            raise
        except Exception as mon_exc:
            _kill_process_group(pid)
            try:
                os.close(read_fd)
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Resource monitor failed while inspecting pid {pid}: {mon_exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from mon_exc

        # 3. Non-blocking check for process completion
        wpid, status = os.waitpid(pid, os.WNOHANG)
        if wpid == pid:
            child_exited = True
            exit_status = status
            break

        time.sleep(poll_interval_sec)

    wall_time_sec = time.monotonic() - start_time

    # Read serialized result from pipe
    raw_bytes = bytearray()
    while True:
        chunk = os.read(read_fd, 65536)
        if not chunk:
            break
        raw_bytes.extend(chunk)
    os.close(read_fd)

    # 4. Check worker termination signals and exit codes
    if os.WIFSIGNALED(exit_status):
        termsig = os.WTERMSIG(exit_status)
        raise WorkerTerminatedError(
            f"Worker process killed by signal {termsig}.",
            terminal_status="WORKER_TERMINATED",
        )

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
        # Propagate terminal status if present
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
