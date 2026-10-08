"""Deterministic real subprocess modes for live reliability measurements."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time


mode = sys.argv[1]
markers = Path(os.environ["QIT_TASK21_MARKERS"])
release = Path(os.environ["QIT_TASK21_RELEASE"])
markers.joinpath(str(os.getpid())).touch()
if mode == "crash":
    os._exit(7)
if mode == "tree":
    child = subprocess.Popen([sys.executable, "-c", "import os,subprocess,sys,time; "
        "from pathlib import Path; "
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']); "
        "Path(sys.argv[1]).joinpath('grandchild-'+str(p.pid)).touch(); time.sleep(20)", str(markers)])
    markers.joinpath("child-" + str(child.pid)).touch()
if mode in ("barrier", "tree"):
    deadline = time.monotonic() + 15
    while not release.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
elif mode == "timeout":
    time.sleep(20)
if mode == "barrier":
    runpy.run_module("qit_solver.http_worker", run_name="__main__")
