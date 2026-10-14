"""Task 28D P15: real Uvicorn stop/start with retained process logs and HTTP chain."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from scripts.task28a_pilot_oracle import check_schedule

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "P15"
FIX = Path("fixtures/task28a/base")
URL = "http://127.0.0.1:8029"


def now():
    return datetime.now(timezone.utc).isoformat()


def start(path):
    log = open(OUT / path, "w")
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "qit_solver.api:app", "--host", "127.0.0.1",
                                "--port", "8029", "--workers", "1"], stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("server exited early")
        try:
            if requests.get(URL + "/health", timeout=.3).status_code == 200:
                return process, log
        except requests.RequestException:
            pass
        time.sleep(.1)
    raise RuntimeError("server did not start")


def post(s, path, *, body=None, files=None):
    r = s.post(URL + "/v1/business/production" + path,
               json=body if files is None else None, files=files, timeout=30)
    return {"status": r.status_code, "body": r.json(), "at_utc": now()}


def fresh(s):
    files = {k: (k + ".csv", (FIX / (k + ".csv")).read_bytes()) for k in ("machines", "jobs", "calendar", "metadata")}
    preview = post(s, "/preview", files=files)
    p = preview["body"]
    approval = post(s, "/approve", body={"preview_id": p["preview_id"], "canonical_sha256": p["canonical_sha256"]})
    return preview, approval


timeline = {"start_utc": now(), "server_port": 8029, "single_worker": True}
server, log = start("restart_server_before.log")
timeline["first_pid"] = server.pid
timeline["first_listen_utc"] = now()
try:
    session = requests.Session()
    preview, approval = fresh(session)
    old_id = approval["body"]["approval_id"]
    old_digest = approval["body"]["canonical_sha256"]
    timeline["prepared_utc"] = now()
    timeline["old_approval_id_sha256"] = hashlib.sha256(old_id.encode()).hexdigest()
    timeline["old_preview_status"] = preview["status"]
    timeline["old_approval_status"] = approval["status"]
finally:
    server.send_signal(signal.SIGTERM)
    timeline["stop_signal_utc"] = now()
    timeline["first_exit_code"] = server.wait(timeout=15)
    timeline["first_exit_utc"] = now()
    log.close()

server, log = start("restart_server_after.log")
timeline["second_pid"] = server.pid
timeline["second_listen_utc"] = now()
try:
    old = post(session, "/decision/solve", body={"approval_id": old_id,
        "canonical_sha256": old_digest, "solver": "exact_reference"})
    new_preview, new_approval = fresh(session)
    new = post(session, "/decision/solve", body={"approval_id": new_approval["body"]["approval_id"],
        "canonical_sha256": new_approval["body"]["canonical_sha256"], "solver": "exact_reference"})
    health = requests.get(URL + "/health", timeout=5)
    timeline["old_after_restart"] = old
    timeline["fresh_preview_status"] = new_preview["status"]
    timeline["fresh_approval_status"] = new_approval["status"]
    timeline["fresh_solve_status"] = new["status"]
    timeline["fresh_canonical_sha256"] = new_approval["body"]["canonical_sha256"]
    timeline["fresh_objective"] = new.get("body", {}).get("result", {}).get("objective_value")
    timeline["fresh_oracle_errors"] = check_schedule(new["body"]["problem"], new["body"]["result"]["solution"],
                                                     new["body"]["result"]["objective_value"]) if new["status"] == 200 else None
    timeline["health_status"] = health.status_code
finally:
    server.send_signal(signal.SIGTERM)
    timeline["second_stop_signal_utc"] = now()
    timeline["second_exit_code"] = server.wait(timeout=15)
    timeline["second_exit_utc"] = now()
    log.close()

(OUT / "restart_http_timeline.json").write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n")
print(timeline)
