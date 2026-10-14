"""Task 28D targeted HTTP evidence capture. Runs only P01/P07/P09/P14 decisions."""
from __future__ import annotations

import hashlib
import json
import statistics
import time
import uuid
from pathlib import Path

import requests

from scripts.task28a_pilot_oracle import check_schedule

ROOT = Path(__file__).resolve().parent
FIX = Path("fixtures/task28a")
URL = "http://127.0.0.1:8028/v1/business/production"
BASE = json.loads((FIX / "base/canonical.json").read_text())
SCALE = json.loads((FIX / "p14_scale/canonical.json").read_text())


def put(path, data):
    dst = ROOT / path
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical_sha(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def post(s, path, *, payload=None, fixture=None, xlsx=False, headers=None):
    files = None
    if fixture:
        folder = FIX / fixture
        files = {"workbook": ("pilot.xlsx", (folder / "pilot.xlsx").read_bytes())} if xlsx else {
            kind: (kind + ".csv", (folder / (kind + ".csv")).read_bytes())
            for kind in ("machines", "jobs", "calendar", "metadata")
        }
    t = time.perf_counter()
    res = s.post(URL + path, json=payload if files is None else None, files=files, headers=headers, timeout=30)
    return {"status": res.status_code, "wall_ms": (time.perf_counter() - t) * 1000, "body": res.json()}


def approve(s, preview, headers=None):
    b = preview["body"]
    payload = {"preview_id": b["preview_id"], "canonical_sha256": b["canonical_sha256"]}
    if "session_epoch" in b:
        payload["session_epoch"] = b["session_epoch"]
    r = post(s, "/approve", payload=payload, headers=headers)
    assert r["status"] == 200, r
    return r


def preview_and_approve(s, fixture="base", xlsx=False):
    p = post(s, "/preview", fixture=fixture, xlsx=xlsx)
    assert p["status"] == 200, p
    return p, approve(s, p)


def decision(s, approval, route, solver=None):
    b = approval["body"]
    payload = {"approval_id": b["approval_id"], "canonical_sha256": b["canonical_sha256"]}
    if "session_epoch" in b:
        payload["session_epoch"] = b["session_epoch"]
    if solver:
        payload["solver"] = solver
    return post(s, "/decision/" + route, payload=payload)


def validated(packet, problem):
    result = packet["result"]
    return {"errors": check_schedule(problem, result["solution"], result["objective_value"]),
            "objective": result["objective_value"], "solver": result["selected_solver"]}


def redact_preview(packet):
    p = json.loads(json.dumps(packet))
    if p["status"] == 200:
        b = p["body"]
        b["preview_id_sha256"] = sha(b.pop("preview_id"))
    return p


def redact_approval(packet):
    p = json.loads(json.dumps(packet))
    if p["status"] == 200:
        b = p["body"]
        b["approval_id_sha256"] = sha(b.pop("approval_id"))
    return p


def main():
    # P01: separate cookie sessions and complete HTTP preview bodies.
    csv_session, xlsx_session = requests.Session(), requests.Session()
    csv = post(csv_session, "/preview", fixture="base")
    xlsx = post(xlsx_session, "/preview", fixture="base", xlsx=True)
    put("P01/csv_http_preview.json", redact_preview(csv))
    put("P01/xlsx_http_preview.json", redact_preview(xlsx))
    c, x = csv["body"], xlsx["body"]
    put("P01/comparison.json", {"csv_status": csv["status"], "xlsx_status": xlsx["status"],
        "csv_valid": c.get("valid"), "xlsx_valid": x.get("valid"),
        "full_canonical_equal": c.get("canonical_problem") == x.get("canonical_problem") == BASE,
        "csv_digest_recomputed": canonical_sha(c["canonical_problem"]),
        "xlsx_digest_recomputed": canonical_sha(x["canonical_problem"]),
        "reported_digests": [c.get("canonical_sha256"), x.get("canonical_sha256")],
        "schema_version_not_in_canonical": all("schema_version" not in b["canonical_problem"] for b in (c, x)),
        "session_cookies_separate": csv_session.cookies.get_dict() != xlsx_session.cookies.get_dict()})

    # P07: old approval becomes stale as soon as an editor starts from it.
    s = requests.Session()
    old_preview, old_approval = preview_and_approve(s)
    old_solve = decision(s, old_approval, "solve", "exact_reference")
    tab = str(uuid.uuid4())
    headers = {"X-QIT-Tab-ID": tab}
    state = post(s, "/editor/state", payload={}, headers=headers)
    start = post(s, "/editor/start", payload={"source": {"kind": "import_approval", "id": old_approval["body"]["approval_id"]},
                                         "session_epoch": state["body"]["session_epoch"]}, headers=headers)
    # Preserve any failure exactly; a fallback source form is not silently substituted.
    put("P07/editor_start.json", {"status": start["status"], "body": {k: v for k, v in start["body"].items() if k != "edit_id"}})
    if start["status"] == 200:
        stale = decision(s, old_approval, "solve", "exact_reference")
        put("P07/stale_solve_http.json", {"old_approval_id_sha256": sha(old_approval["body"]["approval_id"]),
            "original_solve_status": old_solve["status"], "editor_start_status": start["status"],
            "retry_route": "/decision/solve", "retry_status": stale["status"], "retry_body": stale["body"]})

    # P09: compare and both actual candidate plans use one approval ID in one session.
    s = requests.Session()
    p, a = preview_and_approve(s)
    comp = decision(s, a, "compare")
    exact = decision(s, a, "solve", "exact_reference")
    heuristic = decision(s, a, "solve", "classical_heuristic")
    aid_hash = sha(a["body"]["approval_id"])
    put("P09/compare_http.json", comp)
    put("P09/exact_http.json", exact)
    put("P09/heuristic_http.json", heuristic)
    put("P09/baseline_link.json", {"approval_id_sha256_shared_by_all_three_requests": aid_hash,
        "canonical_sha256": a["body"]["canonical_sha256"],
        "compare_status": comp["status"], "exact_status": exact["status"], "heuristic_status": heuristic["status"],
        "compare_problem_equals_fixture": comp["body"].get("problem") == BASE,
        "exact_problem_equals_fixture": exact["body"].get("problem") == BASE,
        "heuristic_problem_equals_fixture": heuristic["body"].get("problem") == BASE,
        "exact_oracle": validated(exact["body"], BASE), "heuristic_oracle": validated(heuristic["body"], BASE),
        "compare_rows": comp["body"].get("rows")})

    # P14: only the four missing decision groups are repeated. Every sample
    # retains a full HTTP decision packet and an independent oracle result.
    groups = [("base-exact_reference", "base", "solve", "exact_reference", BASE, 5000),
              ("base-classical_heuristic", "base", "solve", "classical_heuristic", BASE, 5000),
              ("base-compare", "base", "compare", None, BASE, 5000),
              ("p14_scale-classical_heuristic", "p14_scale", "solve", "classical_heuristic", SCALE, 10000)]
    summaries = {}
    for name, fixture, route, solver, problem, threshold in groups:
        session = requests.Session()
        _, appr = preview_and_approve(session, fixture)
        samples = []
        for index in range(35):
            response = decision(session, appr, route, solver)
            oracle = validated(response["body"], problem) if response["status"] == 200 and route == "solve" else None
            sample = {"index": index, "phase": "warmup" if index < 5 else "measured",
                "route": route, "solver": solver, "fixture": fixture,
                "approval_id_sha256": sha(appr["body"]["approval_id"]),
                "response": response, "oracle": oracle}
            if route == "compare" and response["status"] == 200:
                candidates = {}
                for method in ("exact_reference", "classical_heuristic"):
                    solved = decision(session, appr, "solve", method)
                    candidates[method] = {"response": solved,
                        "oracle": validated(solved["body"], problem) if solved["status"] == 200 else None}
                sample["candidate_solve_evidence"] = candidates
            samples.append(sample)
        put("P14/" + name + "_full_samples.json", samples)
        measured = [v["response"]["wall_ms"] for v in samples[5:]]
        errors = [v["index"] for v in samples if v["response"]["status"] != 200 or
                  (v["oracle"] is not None and v["oracle"]["errors"]) or
                  any(z["response"]["status"] != 200 or z["oracle"]["errors"]
                      for z in v.get("candidate_solve_evidence", {}).values())]
        summaries[name] = {"warmup": 5, "measured": 30, "p95_nearest_rank_ms": sorted(measured)[28],
            "median_ms": statistics.median(measured), "min_ms": min(measured), "max_ms": max(measured),
            "threshold_ms": threshold, "error_indices": errors,
            "within_threshold": sorted(measured)[28] <= threshold and not errors}
        put("P14/decision_summary_incremental.json", summaries)
        print("P14", name, summaries[name], flush=True)
    put("P14/decision_summary.json", summaries)


if __name__ == "__main__":
    main()
