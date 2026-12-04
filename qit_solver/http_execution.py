"""Bounded subprocess execution for every HTTP solver path."""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionConfig:
    timeout_seconds: float = 30.0
    max_timeout_seconds: float = 120.0
    memory_mb: int = 512
    max_active: int = 2

    @classmethod
    def from_environment(cls) -> "ExecutionConfig":
        config = cls(float(os.getenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "30")),
                     float(os.getenv("QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS", "120")),
                     int(os.getenv("QIT_HTTP_SOLVER_MEMORY_MB", "512")),
                     int(os.getenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")))
        if (not 0 < config.timeout_seconds <= config.max_timeout_seconds or
                not 0 < config.max_timeout_seconds <= 120 or config.memory_mb < 128 or config.max_active < 1):
            raise ValueError("Invalid HTTP solver execution configuration")
        return config


class ExecutionFailure(Exception):
    def __init__(self, kind: str):
        self.kind = kind


class SolverCapacity:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = 0

    def acquire(self, limit: int) -> bool:
        with self.lock:
            if self.active >= limit:
                return False
            self.active += 1
            return True

    def release(self) -> None:
        with self.lock:
            self.active -= 1


capacity = SolverCapacity()


OOM_SCORE_ADJ_SOLVER = 1000


def _prefer_oom_victim() -> None:
    # Çözücü çocuk OOM'da önce öldürülsün (ana süreç ve v2 oturumları korunur).
    # Pozitif değer yazmak yetki gerektirmez. Yazılamazsa (Linux dışı, /proc yok,
    # salt okunur) bilerek sessiz geçilir: bu bir iyileştirmedir, güvenlik kapısı
    # değildir; RLIMIT_AS fail-closed kalır ve burada hata yutulması onu etkilemez.
    try:
        with open("/proc/self/oom_score_adj", "w", encoding="ascii") as handle:
            handle.write(str(OOM_SCORE_ADJ_SOLVER))
    except OSError:
        pass


def _memory_limit(memory_mb: int) -> None:
    import resource
    limit = memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    _prefer_oom_victim()


async def _stop(proc: asyncio.subprocess.Process) -> None:
    # A new session makes the group exclusively owned by this request.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        await asyncio.wait_for(proc.communicate(), 0.3)
    except asyncio.TimeoutError:
        pass
    finally:
        # The leader may have exited while a grandchild still owns a pipe.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()


async def execute(kind: str, problem: dict, *, solver: str = "auto", operation: dict | None = None,
                  quantum: dict | None = None, cp_sat: dict | None = None,
                  adaptive_lns: dict | None = None, evidence: bool = False) -> dict:
    if sys.platform != "linux":
        raise ExecutionFailure("unsupported_platform")
    try:
        config = ExecutionConfig.from_environment()
    except (ValueError, OverflowError):
        raise ExecutionFailure("configuration") from None
    if not capacity.acquire(config.max_active):
        raise ExecutionFailure("busy")
    proc = None
    try:
        env = os.environ.copy()
        worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        current_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
        env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1",
                   RAYON_NUM_THREADS="1", MALLOC_ARENA_MAX="2")
        deadline = asyncio.get_running_loop().time() + config.timeout_seconds
        try:
            launch = asyncio.create_task(asyncio.create_subprocess_exec(
                sys.executable, "-m", "qit_solver.http_worker", stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                cwd=worktree_root,
                start_new_session=True, preexec_fn=lambda: _memory_limit(config.memory_mb), env=env))
            try:
                proc = await asyncio.shield(launch)
            except asyncio.CancelledError:
                proc = await launch
                raise
        except asyncio.CancelledError:
            raise
        except Exception:
            # A spawn/pre-exec failure does not establish that RLIMIT_AS was hit.
            raise ExecutionFailure("crash") from None
        request = json.dumps({"kind": kind, "problem": problem, "solver": solver,
                              "operation": operation, "quantum": quantum, "cp_sat": cp_sat,
                              "adaptive_lns": adaptive_lns, "evidence": evidence}, allow_nan=False).encode()
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(request),
                                                     max(0, deadline - asyncio.get_running_loop().time()))
        except asyncio.TimeoutError:
            raise ExecutionFailure("timeout") from None
        if proc.returncode != 0:
            # SIGKILL/SIGSEGV alone cannot identify the cause. Explicit Python,
            # dynamic-linker, C++, or OS ENOMEM allocation failure is observable
            # resource-exhaustion evidence.
            stderr_lower = stderr.lower()
            memory_failure = any(
                marker in stderr_lower
                for marker in (
                    b"memoryerror",
                    b"failed to map segment",
                    b"cannot allocate memory",
                    b"out of memory",
                    b"std::bad_alloc",
                )
            )
            raise ExecutionFailure("resource_limit" if memory_failure else "crash")
        try:
            payload = json.loads(stdout)
            if not isinstance(payload, dict) or payload.get("status") not in ("ok", "error"):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            raise ExecutionFailure("crash") from None
        if payload["status"] == "error":
            raise ExecutionFailure(payload.get("kind", "crash"))
        return payload["result"]
    finally:
        try:
            if proc is not None:
                cleanup = asyncio.create_task(_stop(proc))
                while not cleanup.done():
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        # Keep the slot until the process group is actually gone.
                        continue
                await cleanup
        finally:
            capacity.release()
