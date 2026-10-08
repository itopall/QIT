"""Process-only acceptance hook: preserve HTTP admission and real subprocesses."""
import asyncio
import os
import sys
from pathlib import Path


_launch = asyncio.create_subprocess_exec


async def _acceptance_launch(*args, **kwargs):
    mode_path = os.environ.get("QIT_TASK20_MODE_FILE")
    if mode_path:
        with open(mode_path) as stream:
            mode = stream.read().strip()
        if mode in ("timeout", "barrier"):
            script = Path(__file__).with_name("worker.py")
            return await _launch(sys.executable, str(script), mode, **kwargs)
    return await _launch(*args, **kwargs)


asyncio.create_subprocess_exec = _acceptance_launch
