"""#380 synthetic benchmark, second run (R2): analysis.

Pre-registration: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R2_PROTOCOL.md §5–§6.

Confirmatory family, three paired comparisons of the on-time rate, Bonferroni (each two-sided
98.33%), same cell-stratified percentile bootstrap as the first run (10 000 resamples, seed 380):
    C1  CP_SAT - EDD          (H1)
    C2  CP_SAT - SPT          (H1)
    C3  CP_SAT - CP_SAT_COLD  (H2, effect of the #430 warm start)
A failed CP-SAT arm (warm or cold) counts as on-time rate 0; a failed dispatching arm excludes the
instance from that comparison. Everything else is descriptive and supports no claim.
Synthetic data only: no number produced here supports a claim about a real company's value.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.analyze_380_synthetic_on_time import (  # noqa: E402
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    FAMILY_ALPHA,
    MAX_EXCLUDED_FRACTION,
    PRACTICAL_THRESHOLD,
    SECONDARY_METRICS,
    _mean,
    _stdev,
    load_records,
    on_time_rate,
    sha256_file,
    stratified_bootstrap_ci,
)

ARMS = ("EDD", "SPT", "CP_SAT", "CP_SAT_COLD")
CP_ARMS = ("CP_SAT", "CP_SAT_COLD")
COMPARISONS: Tuple[Tuple[str, str, str], ...] = (
    ("C1", "CP_SAT", "EDD"),
    ("C2", "CP_SAT", "SPT"),
    ("C3", "CP_SAT", "CP_SAT_COLD"),
)


def arm_rate(record: Dict[str, Any], arm: str) -> Optional[float]:
    """On-time rate; a failed CP-SAT arm is 0, a failed dispatching arm is ``None`` (excluded)."""
    rate = on_time_rate(record, arm)
    if rate is None and arm in CP_ARMS:
        return 0.0
    return rate


def paired(records: Sequence[Dict[str, Any]], arm: str, reference: str) -> Tuple[List[Tuple[str, float]], int]:
    pairs: List[Tuple[str, float]] = []
    excluded = 0
    for record in records:
        a, b = arm_rate(record, arm), arm_rate(record, reference)
        if a is None or b is None:
            excluded += 1
            continue
        pairs.append((record["cell"], a - b))
    return pairs, excluded


def _tardy(record: Dict[str, Any], arm: str) -> Optional[int]:
    result = record["arms"][arm]
    return result["tardy_jobs_count"] if result.get("status") == "OK" else None


def analyze(records: Sequence[Dict[str, Any]], resamples: int = BOOTSTRAP_RESAMPLES) -> Dict[str, Any]:
    n_records = len(records)
    alpha_each = FAMILY_ALPHA / len(COMPARISONS)
    comparisons: Dict[str, Any] = {}
    for name, arm, reference in COMPARISONS:
        pairs, excluded = paired(records, arm, reference)
        values = [v for _, v in pairs]
        low, high = stratified_bootstrap_ci(pairs, alpha_each, resamples) if pairs else (None, None)
        inconclusive = bool(n_records and excluded > MAX_EXCLUDED_FRACTION * n_records)
        comparisons[name] = {
            "arm": arm,
            "reference": reference,
            "instances": len(pairs),
            "excluded": excluded,
            "mean_difference": _mean(values),
            "stdev_difference": _stdev(values),
            "ci_level_each": 1.0 - alpha_each,
            "ci_low": low,
            "ci_high": high,
            "better": sum(1 for v in values if v > 0),
            "tie": sum(1 for v in values if v == 0),
            "worse": sum(1 for v in values if v < 0),
            "inconclusive": inconclusive,
            "supported": bool(not inconclusive and low is not None and low > 0),
            "practical_label": (None if low is None or low <= 0 else
                                "ABOVE_PRACTICAL_THRESHOLD" if low >= PRACTICAL_THRESHOLD else
                                "POSITIVE_BELOW_PRACTICAL_THRESHOLD"),
        }

    h1_parts = [comparisons["C1"], comparisons["C2"]]
    if any(c["inconclusive"] for c in h1_parts):
        h1 = "INCONCLUSIVE"
    elif all(c["supported"] for c in h1_parts):
        h1 = "SUPPORTED"
    elif any(c["supported"] for c in h1_parts):
        h1 = "PARTIALLY_SUPPORTED"
    else:
        h1 = "NOT_SUPPORTED"
    c3 = comparisons["C3"]
    h2 = "INCONCLUSIVE" if c3["inconclusive"] else ("SUPPORTED" if c3["supported"] else "NOT_SUPPORTED")

    arm_status = {arm: {"OK": 0, "FAILED": 0} for arm in ARMS}
    failures: List[Dict[str, Any]] = []
    for record in records:
        for arm in ARMS:
            ok = record["arms"][arm].get("status") == "OK"
            arm_status[arm]["OK" if ok else "FAILED"] += 1
            if not ok:
                failures.append({"instance_id": record["instance_id"], "arm": arm,
                                 "error": record["arms"][arm].get("error")})

    # Pre-registered checks (§5.4): the warm start is a floor at the better dispatching rule.
    fix_failures: List[Dict[str, Any]] = []
    hint_problems: List[Dict[str, Any]] = []
    improved = 0
    for record in records:
        warm, edd, spt = _tardy(record, "CP_SAT"), _tardy(record, "EDD"), _tardy(record, "SPT")
        rules = [v for v in (edd, spt) if v is not None]
        if rules:
            best_rule = min(rules)
            if warm is None or warm > best_rule:
                fix_failures.append({"instance_id": record["instance_id"], "warm": warm, "edd": edd, "spt": spt})
            elif warm < best_rule:
                improved += 1
        info = record["arms"]["CP_SAT"].get("warm_start") or {}
        if record["arms"]["CP_SAT"].get("status") == "OK" and (
                info.get("status") != "APPLIED" or info.get("hinted_variables") != info.get("model_variables")):
            hint_problems.append({"instance_id": record["instance_id"], "warm_start": info})

    mean_rate = {}
    for arm in ARMS:
        vals = [arm_rate(r, arm) for r in records]
        mean_rate[arm] = _mean([v for v in vals if v is not None])

    cp_summary = {}
    for arm in CP_ARMS:
        ok = [r for r in records if r["arms"][arm].get("status") == "OK"]
        cp_summary[arm] = {
            "ok": len(ok),
            "proven_optimal": sum(1 for r in ok if r["arms"][arm].get("is_optimal")),
            "feasible_not_proven": sum(1 for r in ok if not r["arms"][arm].get("is_optimal")),
            "failed": n_records - len(ok),
        }

    secondary: Dict[str, Any] = {}
    for metric in SECONDARY_METRICS:
        entry: Dict[str, Any] = {"mean": {}, "paired_difference_cp_sat_minus": {}}
        for arm in ARMS:
            vals = [r["arms"][arm][metric] for r in records
                    if r["arms"][arm].get("status") == "OK" and r["arms"][arm].get(metric) is not None]
            entry["mean"][arm] = _mean(vals)
        for reference in ("EDD", "SPT", "CP_SAT_COLD"):
            pairs = [(r["cell"], r["arms"]["CP_SAT"][metric] - r["arms"][reference][metric]) for r in records
                     if r["arms"]["CP_SAT"].get("status") == "OK" and r["arms"][reference].get("status") == "OK"]
            low, high = stratified_bootstrap_ci(pairs, 0.05, resamples) if pairs else (None, None)
            entry["paired_difference_cp_sat_minus"][reference] = {
                "instances": len(pairs), "mean": _mean([v for _, v in pairs]),
                "ci95_uncorrected_low": low, "ci95_uncorrected_high": high,
            }
        secondary[metric] = entry

    def group_row(group: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        row: Dict[str, Any] = {"instances": len(group)}
        for arm in ARMS:
            row[f"on_time_{arm}"] = _mean([v for v in (arm_rate(r, arm) for r in group) if v is not None])
        for arm in CP_ARMS:
            row[f"{arm}_proven_optimal"] = sum(1 for r in group if r["arms"][arm].get("is_optimal"))
            row[f"{arm}_failed"] = sum(1 for r in group if r["arms"][arm].get("status") != "OK")
        return row

    by_cell: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_cell[record["cell"]].append(record)
    cells = []
    for cell in sorted(by_cell, key=lambda c: (by_cell[c][0]["n"], by_cell[c][0]["m"], by_cell[c][0]["tf"],
                                               by_cell[c][0]["setup"])):
        first = by_cell[cell][0]
        cells.append({"cell": cell, "n": first["n"], "m": first["m"], "tf": first["tf"], "setup": first["setup"],
                      **group_row(by_cell[cell])})
    by_setup = {("setup" if flag else "no_setup"): group_row([r for r in records if bool(r["setup"]) == flag])
                for flag in (False, True) if any(bool(r["setup"]) == flag for r in records)}

    loads = [r["loadavg_1m_before"] for r in records if r.get("loadavg_1m_before") is not None]
    return {
        "run": "R2",
        "evidence_label": "synthetic / open loop / pre-registered",
        "claim_ceiling": "Synthetic data only; not a claim about a real company's value.",
        "instances": n_records,
        "arm_runs_total": n_records * len(ARMS),
        "arm_status": arm_status,
        "failures": failures,
        "bootstrap": {"resamples": resamples, "seed": BOOTSTRAP_SEED, "stratified_by": "cell",
                      "multiplicity": "Bonferroni over 3 confirmatory comparisons"},
        "mean_on_time_rate": mean_rate,
        "comparisons": comparisons,
        "verdict_h1": h1,
        "verdict_h2": h2,
        "checks": {
            "fix_failures": fix_failures,
            "hint_problems": hint_problems,
            "warm_strictly_better_than_best_rule": improved,
        },
        "cp_sat": cp_summary,
        "secondary_descriptive": secondary,
        "cells_descriptive": cells,
        "setup_split_descriptive": by_setup,
        "loadavg_1m_before": {"mean": _mean(loads), "max": max(loads) if loads else None},
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("results", type=Path)
    parser.add_argument("--out", type=Path, default=None, help="write the summary JSON here")
    args = parser.parse_args(argv)
    summary = analyze(load_records(args.results))
    summary["results_file"] = args.results.name
    summary["results_sha256"] = sha256_file(args.results)
    text = json.dumps(summary, sort_keys=True, indent=1)
    if args.out is not None:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
