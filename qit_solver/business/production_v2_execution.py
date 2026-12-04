"""Linux resource envelope for the v2 import subprocess."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import resource
import signal
import sys
import threading

from qit_solver.oom_priority import prefer_oom_victim
from qit_solver.subprocess_env import child_environment


class ImportFailure(Exception):
    def __init__(self, code: str, status: int, issue: dict | None = None):
        self.code, self.status = code, status
        self.issue = issue or {"file": "yükleme", "row": None, "column": None,
                               "code": code, "message": code}


_lock = threading.Lock()
_active = False


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (5, 6))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    prefer_oom_victim()


async def import_isolated(files: dict[str, tuple[str, bytes]]) -> dict:
    global _active
    with _lock:
        if _active:
            raise ImportFailure("IMPORT_BUSY", 429)
        _active = True
    proc = None
    try:
        payload = json.dumps({"files": {key: {"name": name, "data": base64.b64encode(data).decode("ascii")}
                                       for key, (name, data) in files.items()}}, separators=(",", ":")).encode()
        launch = asyncio.create_task(asyncio.create_subprocess_exec(
            sys.executable, "-m", "qit_solver.business.production_v2_worker",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, preexec_fn=_limits, start_new_session=True,
            env=child_environment({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})))
        try:
            proc = await asyncio.shield(launch)
        except asyncio.CancelledError:
            proc = await launch
            raise
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(payload), 10)
        except asyncio.TimeoutError:
            raise ImportFailure("IMPORT_RESOURCE_LIMIT", 413) from None
        if proc.returncode != 0:
            if proc.returncode == -signal.SIGXCPU or b"MemoryError" in stderr:
                raise ImportFailure("IMPORT_RESOURCE_LIMIT", 413)
            raise ImportFailure("INTERNAL_ERROR", 500)
        try:
            result = json.loads(stdout)
        except (ValueError, UnicodeDecodeError):
            raise ImportFailure("INTERNAL_ERROR", 500) from None
        if not result.get("ok"):
            raise ImportFailure(result["code"], result["status"], result["issue"])
        return result["result"]
    finally:
        if proc is not None and proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()
        with _lock:
            _active = False
