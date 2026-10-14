"""Task 28D P14 controlled retake: full packets, oracle, CPU/RAM per sample."""
import json
import statistics
from pathlib import Path

import psutil
import requests

from api_rework import BASE, SCALE, ROOT, decision, preview_and_approve, put, sha, validated

OUT = ROOT / "P14" / "attempt2"
OUT.mkdir(exist_ok=True)
GROUPS = [
    ("base-exact_reference", "base", "solve", "exact_reference", BASE, 5000),
    ("base-classical_heuristic", "base", "solve", "classical_heuristic", BASE, 5000),
    ("base-compare", "base", "compare", None, BASE, 5000),
    ("p14_scale-classical_heuristic", "p14_scale", "solve", "classical_heuristic", SCALE, 10000),
]
summary = {}
psutil.cpu_percent(interval=None)
for name, fixture, route, solver, reference, limit in GROUPS:
    session = requests.Session()
    _, approval = preview_and_approve(session, fixture)
    samples = []
    for index in range(35):
        response = decision(session, approval, route, solver)
        record = {
            "index": index, "phase": "warmup" if index < 5 else "measured", "fixture": fixture,
            "route": route, "solver": solver,
            "approval_id_sha256": sha(approval["body"]["approval_id"]),
            "response": response,
            "cpu_percent": psutil.cpu_percent(interval=None),
            "mem_available_bytes": psutil.virtual_memory().available,
        }
        if response["status"] == 200:
            if route == "solve":
                record["oracle"] = validated(response["body"], reference)
                record["response_problem_equals_reference"] = response["body"]["problem"] == reference
            else:
                record["compare_problem_equals_reference"] = response["body"]["problem"] == reference
                candidates = {}
                for method in ("exact_reference", "classical_heuristic"):
                    solved = decision(session, approval, "solve", method)
                    candidates[method] = {
                        "response": solved,
                        "oracle": validated(solved["body"], reference) if solved["status"] == 200 else None,
                        "response_problem_equals_reference": solved["body"].get("problem") == reference,
                    }
                record["candidate_solve_evidence"] = candidates
        samples.append(record)
    path = OUT / (name + "_full_samples.json")
    path.write_text(json.dumps(samples, ensure_ascii=False, indent=2) + "\n")
    measured = sorted(v["response"]["wall_ms"] for v in samples[5:])
    invalid = [v["index"] for v in samples if v["response"]["status"] != 200 or
               ("oracle" in v and (v["oracle"]["errors"] or not v["response_problem_equals_reference"])) or
               ("candidate_solve_evidence" in v and any(c["response"]["status"] != 200 or
                   c["oracle"]["errors"] or not c["response_problem_equals_reference"]
                   for c in v["candidate_solve_evidence"].values()))]
    summary[name] = {"n_warmup": 5, "n_measured": 30,
        "p95_nearest_rank_ms": measured[28], "median_ms": statistics.median(measured),
        "min_ms": measured[0], "max_ms": measured[-1], "threshold_ms": limit,
        "invalid_sample_indices": invalid, "within_threshold": measured[28] <= limit and not invalid}
    (OUT / "summary_incremental.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(name, summary[name], flush=True)
(OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
