"""#430 R4 synthetic benchmark: analysis.

Pre-registration: docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_PROTOCOL.md §5–§6.

Confirmatory (H1, the proposed #430 closure criterion): on every instance, warm-started CP-SAT
returns a VALID schedule, applied a complete warm-start hint, and its tardy-job count is at most
min(EDD, SPT). Any instance that breaks one of these is a violation; H1 is SUPPORTED only with zero
violations. An instance where a dispatching rule failed is excluded from H1 and listed; more than
1 % excluded instances make H1 INCONCLUSIVE.

A warm-start fallback (``solution_source == "WARM_START_PLAN"``: CP-SAT returned no solution and
the solver returned its validated warm-start plan) is not a violation; it is counted below.

Everything else is descriptive and supports no claim: on-time differences CP_SAT - EDD and
CP_SAT - SPT with a cell-stratified percentile bootstrap (95 %, 10 000 resamples, seed 430), overall
and per route x calendar group; strict improvements over the better rule; CP-SAT statuses; seconds;
peak RSS. Synthetic data only: no number produced here supports a claim about a real company's value.
"""

from __future__ import annotations

import argparse
import statistics
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.analyze_380_synthetic_on_time import (  # noqa: E402
    _mean,
    load_records,
    on_time_rate,
    sha256_file,
    stratified_bootstrap_ci,
)

ARMS = ("EDD", "SPT", "CP_SAT")
RULES = ("EDD", "SPT")
MAX_EXCLUDED_FRACTION = 0.01
DESCRIPTIVE_ALPHA = 0.05
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 430
GROUPS: Tuple[Tuple[int, bool], ...] = ((1, False), (1, True), (2, False), (2, True))


def _tardy(record: Dict[str, Any], arm: str) -> Optional[int]:
    result = record["arms"][arm]
    return result["tardy_jobs_count"] if result.get("status") == "OK" else None


def criterion_check(record: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """``("EXCLUDED" | "VIOLATION" | "MET", reason)`` for one instance under H1."""
    rules = [_tardy(record, r) for r in RULES]
    if any(v is None for v in rules):
        failed = [r for r, v in zip(RULES, rules) if v is None]
        return "EXCLUDED", f"rule failed: {failed}"
    warm = record["arms"]["CP_SAT"]
    if warm.get("status") != "OK":
        return "VIOLATION", f"CP_SAT failed: {warm.get('error')}"
    info = warm.get("warm_start") or {}
    if info.get("status") != "APPLIED":
        return "VIOLATION", f"warm start not applied: {info}"
    if info.get("hinted_variables") != info.get("model_variables"):
        return "VIOLATION", f"warm start hint incomplete: {info}"
    if warm["tardy_jobs_count"] > min(rules):
        return "VIOLATION", f"CP_SAT {warm['tardy_jobs_count']} > min(EDD, SPT) {min(rules)}"
    return "MET", None


def _ci(pairs: List[Tuple[str, float]], resamples: int) -> Dict[str, Any]:
    if not pairs:
        return {"n": 0, "mean": None, "ci95": None}
    low, high = stratified_bootstrap_ci(pairs, DESCRIPTIVE_ALPHA, resamples=resamples, seed=BOOTSTRAP_SEED)
    return {"n": len(pairs), "mean": _mean([v for _, v in pairs]), "ci95": [low, high]}


def _rate(record: Dict[str, Any], arm: str) -> Optional[float]:
    rate = on_time_rate(record, arm)
    return 0.0 if rate is None and arm == "CP_SAT" else rate


def describe(records: Sequence[Dict[str, Any]], resamples: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for rule in RULES:
        pairs = [(r["cell"], _rate(r, "CP_SAT") - _rate(r, rule)) for r in records if _rate(r, rule) is not None]
        out[f"CP_SAT-{rule}"] = _ci(pairs, resamples)
    statuses = Counter((r["arms"]["CP_SAT"].get("solver_status") or r["arms"]["CP_SAT"].get("error") or "?")
                       for r in records)
    better = sum(1 for r in records
                 if None not in (_tardy(r, "CP_SAT"), _tardy(r, "EDD"), _tardy(r, "SPT"))
                 and _tardy(r, "CP_SAT") < min(_tardy(r, "EDD"), _tardy(r, "SPT")))
    sources = Counter(r["arms"]["CP_SAT"].get("solution_source") or "NONE" for r in records)
    # Size guard (protocol §5.2): estimate / budget for every MODEL_SIZE_LIMIT fallback.
    guard = [r["arms"]["CP_SAT"].get("model_size_check") or {} for r in records
             if r["arms"]["CP_SAT"].get("warm_start_fallback_reason") == "MODEL_SIZE_LIMIT"]
    ratios = sorted(g["estimated_peak_address_space_mib"] / g["budget_mib"] for g in guard
                    if isinstance(g.get("estimated_peak_address_space_mib"), (int, float)) and g.get("budget_mib"))
    rss = [r["arms"]["CP_SAT"].get("maxrss_kib_after") for r in records]
    rss = [v for v in rss if isinstance(v, (int, float))]
    out.update({
        "instances": len(records),
        "cp_sat_status_counts": dict(sorted(statuses.items())),
        "cp_sat_strictly_better_than_both_rules": better,
        "cp_sat_solution_source_counts": dict(sorted(sources.items())),
        "mean_on_time": {arm: _mean([v for v in (on_time_rate(r, arm) for r in records) if v is not None]) for arm in ARMS},
        "mean_cp_sat_seconds": _mean([r["arms"]["CP_SAT"]["seconds"] for r in records
                                      if isinstance(r["arms"]["CP_SAT"].get("seconds"), (int, float))]),
        "max_cp_sat_rss_kib": max(rss) if rss else None,
        "model_size_limit_estimate_to_budget": {
            "instances": len(guard),
            "with_size_check": len(ratios),
            "min": ratios[0] if ratios else None,
            "median": statistics.median(ratios) if ratios else None,
            "max": ratios[-1] if ratios else None,
        },
    })
    return out


def analyze(records: Sequence[Dict[str, Any]], resamples: int = BOOTSTRAP_RESAMPLES) -> Dict[str, Any]:
    checks = [(r["instance_id"], *criterion_check(r)) for r in records]
    violations = [{"instance_id": i, "reason": why} for i, verdict, why in checks if verdict == "VIOLATION"]
    excluded = [{"instance_id": i, "reason": why} for i, verdict, why in checks if verdict == "EXCLUDED"]
    met = sum(1 for _, verdict, _ in checks if verdict == "MET")
    if records and len(excluded) / len(records) > MAX_EXCLUDED_FRACTION:
        verdict = "INCONCLUSIVE"
    elif not records:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "SUPPORTED" if not violations else "NOT_SUPPORTED"
    by_group: Dict[str, Any] = {}
    grouped: Dict[Tuple[int, bool], List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["route"], r["calendar"])].append(r)
    for route, calendar in GROUPS:
        by_group[f"route={route}|cal={1 if calendar else 0}"] = describe(grouped[(route, calendar)], resamples)
    return {
        "run": "R4",
        "instances": len(records),
        "h1": {
            "verdict": verdict,
            "met": met,
            "violations": violations,
            "excluded": excluded,
            "max_excluded_fraction": MAX_EXCLUDED_FRACTION,
        },
        "descriptive_overall": describe(records, resamples),
        "descriptive_by_route_calendar": by_group,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("results", type=Path)
    parser.add_argument("--resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    args = parser.parse_args(argv)
    result = analyze(load_records(args.results), args.resamples)
    result["results_sha256"] = sha256_file(args.results)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
