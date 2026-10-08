"""Real child used by live acceptance; normal mode uses the product worker."""
import os
import runpy
import sys
import time
from pathlib import Path


mode = sys.argv[1]
if mode == "timeout":
    Path(os.environ["QIT_TASK20_PID_FILE"]).write_text(str(os.getpid()))
    time.sleep(20)
elif mode == "barrier":
    Path(os.environ["QIT_TASK20_MARKERS"], str(os.getpid())).touch()
    deadline = time.monotonic() + 10
    while not Path(os.environ["QIT_TASK20_RELEASE"]).exists():
        if time.monotonic() > deadline:
            raise RuntimeError("acceptance barrier deadline")
        time.sleep(0.01)
    runpy.run_module("qit_solver.http_worker", run_name="__main__")
