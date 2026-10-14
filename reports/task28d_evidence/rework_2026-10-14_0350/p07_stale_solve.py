"""Task 28D P07: capture the old solve rejection after a real calendar edit."""
import hashlib
import json
import uuid
from pathlib import Path

import requests

from scripts.task28a_pilot_oracle import check_schedule

ROOT = Path(__file__).resolve().parent
FIX = Path("fixtures/task28a/base")
URL = "http://127.0.0.1:8028/v1/business/production"


def post(session, route, body=None, *, files=None, headers=None):
    r = session.post(URL + route, json=body if files is None else None, files=files, headers=headers, timeout=30)
    return r.status_code, r.json()


def put(name, body):
    (ROOT / "P07" / name).write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")


session = requests.Session()
files = {k: (k + ".csv", (FIX / (k + ".csv")).read_bytes()) for k in ("machines", "jobs", "calendar", "metadata")}
ps, preview = post(session, "/preview", files=files)
aps, approval = post(session, "/approve", {"preview_id": preview["preview_id"], "canonical_sha256": preview["canonical_sha256"]})
old_id = approval["approval_id"]
old_payload = {"approval_id": old_id, "canonical_sha256": approval["canonical_sha256"], "solver": "exact_reference"}
old_status, old_result = post(session, "/decision/solve", old_payload)
tab = {"X-QIT-Tab-ID": str(uuid.uuid4())}
ss, state = post(session, "/editor/state", {}, headers=tab)
source = {"kind": "import_approval", "id": old_id, "canonical_sha256": approval["canonical_sha256"]}
es, started = post(session, "/editor/start", {"source": source, "session_epoch": state["session_epoch"]}, headers=tab)
assert (ps, aps, old_status, ss, es) == (200, 200, 200, 200, 200), (ps, aps, old_status, ss, es, started)
old_retry_status, old_retry = post(session, "/decision/solve", old_payload)
base = started["source_canonical"]
calendars = {}
for machine, calendar in base["machine_calendars"].items():
    calendars[machine] = {}
    for kind, intervals in calendar.items():
        values = [[3, 5] if machine == "M1" and kind == "maintenance" and value == [3, 4] else value
                  for value in intervals]
        calendars[machine][kind] = [{"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)} for a, b in values]
wire = {"edit_id": started["edit_id"], "session_epoch": started["session_epoch"],
        "editor_revision": 0, "horizon": str(base["horizon"]), "time_unit": base["time_unit"],
        "machine_calendars": calendars}
eps, edited = post(session, "/editor/preview", wire, headers=tab)
assert eps == 200, edited
nas, new_approval = post(session, "/approve", {"preview_id": edited["preview_id"],
    "canonical_sha256": edited["canonical_sha256"], "session_epoch": edited["session_epoch"]}, headers=tab)
assert nas == 200, new_approval
new_payload = {"approval_id": new_approval["approval_id"], "canonical_sha256": new_approval["canonical_sha256"],
               "session_epoch": new_approval["session_epoch"], "solver": "exact_reference"}
ns, new_result = post(session, "/decision/solve", new_payload, headers=tab)
record = {"source": "new HTTP rework run", "old_approval_id_sha256": hashlib.sha256(old_id.encode()).hexdigest(),
    "old_solve_initial_status": old_status, "editor_start_status": es,
    "old_solve_retry_status": old_retry_status, "old_solve_retry_body": old_retry,
    "editor_preview_status": eps, "editor_preview_digest": edited["canonical_sha256"],
    "new_approval_status": nas, "new_solve_status": ns,
    "new_solve_objective": new_result.get("result", {}).get("objective_value"),
    "new_solve_oracle_errors": check_schedule(edited["canonical_problem"], new_result["result"]["solution"],
                                              new_result["result"]["objective_value"]) if ns == 200 else None}
put("stale_solve_and_recovery.json", record)
print(record)
