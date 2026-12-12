"""#380 synthetic benchmark analysis: paired on-time-rate comparison with a stratified bootstrap.

Pre-registration: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md §5–§6.

Primary: D_i = r_i(CP-SAT) - r_i(baseline) for baseline in {EDD, SPT}; mean over instances with a
paired percentile bootstrap stratified by grid cell (10 000 resamples, seed 380). Two confirmatory
comparisons, Bonferroni: each interval is two-sided 97.5%. A failed CP-SAT arm counts as on-time
rate 0; a failed baseline arm excludes the instance from that comparison.

Secondary metrics are descriptive (uncorrected 95% intervals) and support no claim.
Synthetic data only: no number produced here supports a claim about a real company's value.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

BASELINES = ("EDD", "SPT")
ARMS = ("EDD", "SPT", "CP_SAT")
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 380
FAMILY_ALPHA = 0.05
PRACTICAL_THRESHOLD = 0.05  # 5 percentage points; placeholder chosen at pre-registration
MAX_EXCLUDED_FRACTION = 0.01
SECONDARY_METRICS = ("tardy_jobs_count", "total_tardiness", "makespan", "seconds")


def load_records(path: Path) -> List[Dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(json.loads(line))
    ids = [r["instance_id"] for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate instance_id in results; refusing to analyse")
    return records


def on_time_rate(record: Dict[str, Any], arm: str) -> Optional[float]:
    """On-time rate of one arm; ``None`` when the arm failed."""
    result = record["arms"][arm]
    if result.get("status") != "OK":
        return None
    return (record["n"] - result["tardy_jobs_count"]) / record["n"]


def paired_differences(records: Sequence[Dict[str, Any]], baseline: str) -> Tuple[List[Tuple[str, float]], int]:
    """(cell, D_i) pairs for CP-SAT minus ``baseline``; second value counts excluded instances."""
    pairs: List[Tuple[str, float]] = []
    excluded = 0
    for record in records:
        base = on_time_rate(record, baseline)
        if base is None:
            excluded += 1
            continue
        cp = on_time_rate(record, "CP_SAT")
        pairs.append((record["cell"], (0.0 if cp is None else cp) - base))
    return pairs, excluded


def stratified_bootstrap_ci(pairs: Sequence[Tuple[str, float]], alpha: float,
                            resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> Tuple[float, float]:
    """Percentile interval of the mean; instances are resampled with replacement inside each cell.

    Bounds: sorted[floor(alpha/2 * B)] and sorted[ceil((1 - alpha/2) * B) - 1].
    """
    by_cell: Dict[str, List[float]] = defaultdict(list)
    for cell, value in pairs:
        by_cell[cell].append(value)
    cells = [by_cell[c] for c in sorted(by_cell)]
    total = sum(len(c) for c in cells)
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        acc = 0.0
        for values in cells:
            size = len(values)
            for _ in range(size):
                acc += values[rng.randrange(size)]
        means.append(acc / total)
    means.sort()
    low = means[int(math.floor(alpha / 2.0 * resamples))]
    high = means[int(math.ceil((1.0 - alpha / 2.0) * resamples)) - 1]
    return low, high


def _mean(values: Sequence[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _stdev(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    mu = sum(values) / len(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / (len(values) - 1))


def analyze(records: Sequence[Dict[str, Any]], resamples: int = BOOTSTRAP_RESAMPLES) -> Dict[str, Any]:
    n_records = len(records)
    alpha_each = FAMILY_ALPHA / len(BASELINES)
    primary: Dict[str, Any] = {}
    for baseline in BASELINES:
        pairs, excluded = paired_differences(records, baseline)
        values = [v for _, v in pairs]
        low, high = stratified_bootstrap_ci(pairs, alpha_each, resamples) if pairs else (None, None)
        primary[baseline] = {
            "instances": len(pairs),
            "excluded_baseline_failed": excluded,
            "mean_difference": _mean(values),
            "stdev_difference": _stdev(values),
            "ci_level_each": 1.0 - alpha_each,
            "ci_low": low,
            "ci_high": high,
            "cp_sat_better": sum(1 for v in values if v > 0),
            "tie": sum(1 for v in values if v == 0),
            "cp_sat_worse": sum(1 for v in values if v < 0),
            "supported": bool(low is not None and low > 0),
            "practical_label": (None if low is None or low <= 0 else
                                "ABOVE_PRACTICAL_THRESHOLD" if low >= PRACTICAL_THRESHOLD else
                                "POSITIVE_BELOW_PRACTICAL_THRESHOLD"),
        }

    max_excluded = max(primary[b]["excluded_baseline_failed"] for b in BASELINES)
    supported = [b for b in BASELINES if primary[b]["supported"]]
    if n_records and max_excluded > MAX_EXCLUDED_FRACTION * n_records:
        verdict = "INCONCLUSIVE"
    elif len(supported) == len(BASELINES):
        verdict = "SUPPORTED"
    elif supported:
        verdict = "PARTIALLY_SUPPORTED"
    else:
        verdict = "NOT_SUPPORTED"

    arm_status = {arm: {"OK": 0, "FAILED": 0} for arm in ARMS}
    failures: List[Dict[str, Any]] = []
    for record in records:
        for arm in ARMS:
            ok = record["arms"][arm].get("status") == "OK"
            arm_status[arm]["OK" if ok else "FAILED"] += 1
            if not ok:
                failures.append({"instance_id": record["instance_id"], "arm": arm,
                                 "error": record["arms"][arm].get("error")})

    rates = {arm: [on_time_rate(r, arm) for r in records] for arm in ARMS}
    mean_rate = {
        "EDD": _mean([v for v in rates["EDD"] if v is not None]),
        "SPT": _mean([v for v in rates["SPT"] if v is not None]),
        # Same convention as the primary analysis: a failed CP-SAT arm counts as 0.
        "CP_SAT": _mean([0.0 if v is None else v for v in rates["CP_SAT"]]),
    }

    cp_ok = [r for r in records if r["arms"]["CP_SAT"].get("status") == "OK"]
    cp_summary = {
        "ok": len(cp_ok),
        "proven_optimal": sum(1 for r in cp_ok if r["arms"]["CP_SAT"].get("is_optimal")),
        "feasible_not_proven": sum(1 for r in cp_ok if not r["arms"]["CP_SAT"].get("is_optimal")),
        "failed": n_records - len(cp_ok),
    }

    secondary: Dict[str, Any] = {}
    for metric in SECONDARY_METRICS:
        entry: Dict[str, Any] = {"mean": {}, "paired_difference_cp_sat_minus": {}}
        for arm in ARMS:
            vals = [r["arms"][arm][metric] for r in records
                    if r["arms"][arm].get("status") == "OK" and r["arms"][arm].get(metric) is not None]
            entry["mean"][arm] = _mean(vals)
        for baseline in BASELINES:
            pairs = [(r["cell"], r["arms"]["CP_SAT"][metric] - r["arms"][baseline][metric]) for r in records
                     if r["arms"]["CP_SAT"].get("status") == "OK" and r["arms"][baseline].get("status") == "OK"]
            low, high = stratified_bootstrap_ci(pairs, 0.05, resamples) if pairs else (None, None)
            entry["paired_difference_cp_sat_minus"][baseline] = {
                "instances": len(pairs), "mean": _mean([v for _, v in pairs]),
                "ci95_uncorrected_low": low, "ci95_uncorrected_high": high,
            }
        secondary[metric] = entry

    by_cell: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_cell[record["cell"]].append(record)
    cells = []
    for cell in sorted(by_cell, key=lambda c: (by_cell[c][0]["n"], by_cell[c][0]["m"], by_cell[c][0]["tf"],
                                               by_cell[c][0]["setup"])):
        group = by_cell[cell]
        first = group[0]
        row: Dict[str, Any] = {"cell": cell, "n": first["n"], "m": first["m"], "tf": first["tf"],
                               "setup": first["setup"], "instances": len(group)}
        for arm in ARMS:
            vals = [on_time_rate(r, arm) for r in group]
            if arm == "CP_SAT":
                vals = [0.0 if v is None else v for v in vals]
            else:
                vals = [v for v in vals if v is not None]
            row[f"on_time_{arm}"] = _mean(vals)
        row["cp_sat_proven_optimal"] = sum(1 for r in group if r["arms"]["CP_SAT"].get("is_optimal"))
        row["cp_sat_failed"] = sum(1 for r in group if r["arms"]["CP_SAT"].get("status") != "OK")
        secs = [r["arms"]["CP_SAT"]["seconds"] for r in group if r["arms"]["CP_SAT"].get("seconds") is not None]
        row["cp_sat_mean_seconds"] = _mean(secs)
        cells.append(row)

    loads = [r["loadavg_1m_before"] for r in records if r.get("loadavg_1m_before") is not None]
    return {
        "evidence_label": "synthetic / open loop / pre-registered",
        "claim_ceiling": "Synthetic data only; not a claim about a real company's value.",
        "instances": n_records,
        "arm_runs_total": n_records * len(ARMS),
        "arm_status": arm_status,
        "failures": failures,
        "bootstrap": {"resamples": resamples, "seed": BOOTSTRAP_SEED, "stratified_by": "cell",
                      "multiplicity": "Bonferroni over 2 confirmatory comparisons"},
        "mean_on_time_rate": mean_rate,
        "primary": primary,
        "verdict": verdict,
        "cp_sat": cp_summary,
        "secondary_descriptive": secondary,
        "cells_exploratory": cells,
        "loadavg_1m_before": {"mean": _mean(loads), "max": max(loads) if loads else None},
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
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
