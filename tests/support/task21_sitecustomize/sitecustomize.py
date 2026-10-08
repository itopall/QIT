"""Local HTTP load fixture: replace only the subprocess command, not admission."""
import asyncio
import os
import sys
from pathlib import Path


_launch = asyncio.create_subprocess_exec


async def _controlled_launch(*args, **kwargs):
    mode_file = os.environ.get("QIT_TASK21_MODE_FILE")
    if mode_file:
        mode = Path(mode_file).read_text().strip()
        if mode != "normal":
            return await _launch(sys.executable, str(Path(__file__).with_name("worker.py")), mode, **kwargs)
    return await _launch(*args, **kwargs)


asyncio.create_subprocess_exec = _controlled_launch
