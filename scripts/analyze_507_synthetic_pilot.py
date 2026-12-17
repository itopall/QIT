"""#507 realistic synthetic pilot (SP): analysis (§5, §6).

Primary metric: per counted period, on-time rate of the jobs due in that period; paired difference
QIT - baseline in percentage points; estimand: equal-weight mean over all counted periods.
Uncertainty: paired percentile bootstrap, clustered by history and stratified by cell (each resample
draws, within every cell, as many histories with replacement as the cell has, and takes all their
counted periods), 10 000 resamples, bootstrap seed 507. Decision: Holm over C1-C3 at alpha = 0.05 with the
bootstrap p value p = min(1, 2 min(P*(mean <= 0), P*(mean >= 0))). Magnitude: Bonferroni simultaneous 95%
interval (each two-sided 98.33%). Secondary metrics: uncorrected 95% cluster intervals, descriptive only.

Only period lines whose ``run_uid`` belongs to an ``OK`` run in ``runs.jsonl`` are read.
Synthetic data only: no result of this analysis supports a claim about a real company's value.

Usage:
    /usr/bin/python3 -E -B /abs/scripts/analyze_507_synthetic_pilot.py --out-dir /abs/reports/507_synthetic_pilot
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ARMS: Tuple[str, ...] = ("EDD", "SPT", "BEST_RULE", "QIT")
COMPARISONS: Tuple[Tuple[str, str, str, str], ...] = (
    ("C1", "QIT", "EDD", "H1"),
    ("C2", "QIT", "SPT", "H1"),
    ("C3", "QIT", "BEST_RULE", "H2"),
)
ALPHA = 0.05
RESAMPLES = 10_000
BOOTSTRAP_SEED = 507
PRACTICAL_THRESHOLD_PP = 5.0  # K5
QIT_FAILURE_SHARE_LIMIT = 0.01  # §6
BASELINE_EXCLUSION_LIMIT = 0.025  # §6, failed baseline histories of one comparison
QIT_HISTORY_EXCLUSION_LIMIT = 0.025  # §6, failed QIT histories (timeout, crash, audit error): all of C1-C3
PLANNED_HISTORIES = 48  # K3 (c1), PR #510: 12 per cell; 2.5% of 48 still means two or more
SECONDARY_METRICS: Tuple[str, ...] = (
    "on_time_rate", "total_tardiness", "max_tardiness", "wip_end", "mean_flow_time", "setup_time_total",
    "utilization", "utilization_incl_setup", "rush_on_time_rate", "plan_nervousness",
)
MACHINE_COUNT = 4  # P3
PERIOD_MINUTES = 4800  # §3.1


# --- Statistics -----------------------------------------------------------------------------------


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics (type 7)."""
    if not sorted_values:
        raise ValueError("quantile of an empty sequence")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be in [0, 1]")
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def pooled_mean(clusters: Iterable[Sequence[float]]) -> Optional[float]:
    total = count = 0.0
    for values in clusters:
        total += sum(values)
        count += len(values)
    return total / count if count else None


def cluster_bootstrap(strata: Dict[Any, List[List[float]]], resamples: int = RESAMPLES,
                      seed: int = BOOTSTRAP_SEED) -> List[float]:
    """Sorted bootstrap distribution of the pooled (equal-weight per value) mean.

    ``strata`` maps a cell to its clusters (one list of period values per history). Each resample draws,
    within every cell, as many clusters with replacement as that cell has.
    """
    rng = random.Random(seed)
    keys = sorted(strata, key=repr)
    out: List[float] = []
    for _ in range(resamples):
        total = count = 0.0
        for key in keys:
            clusters = strata[key]
            n = len(clusters)
            for _ in range(n):
                values = clusters[rng.randrange(n)]
                total += sum(values)
                count += len(values)
        if count:
            out.append(total / count)
    out.sort()
    return out


def bootstrap_p_value(distribution: Sequence[float]) -> float:
    if not distribution:
        return 1.0
    n = len(distribution)
    below = sum(1 for x in distribution if x <= 0) / n
    above = sum(1 for x in distribution if x >= 0) / n
    return min(1.0, 2.0 * min(below, above))


def holm(p_values: Dict[str, float], alpha: float = ALPHA) -> Dict[str, bool]:
    """Holm step-down: sort ascending, test the i-th at alpha / (k - i), stop at the first non-rejection."""
    order = sorted(p_values, key=lambda name: (p_values[name], name))
    k = len(order)
    rejected = {name: False for name in order}
    for i, name in enumerate(order):
        if p_values[name] <= alpha / (k - i):
            rejected[name] = True
        else:
            break
    return rejected


def interval(distribution: Sequence[float], level: float) -> Tuple[Optional[float], Optional[float]]:
    if not distribution:
        return None, None
    tail = (1.0 - level) / 2.0
    return quantile(distribution, tail), quantile(distribution, 1.0 - tail)


def mde(sigma_h: float, n_histories: int = PLANNED_HISTORIES, alpha: float = ALPHA, comparisons: int = 3,
        power: float = 0.80) -> float:
    """§3.1: MDE = (z_{1 - alpha/(2k)} + z_{power}) x sigma_h / sqrt(n); alpha/6 for k = 3."""
    z = statistics.NormalDist()
    return (z.inv_cdf(1.0 - alpha / (2 * comparisons)) + z.inv_cdf(power)) * sigma_h / math.sqrt(n_histories)


# --- Loading --------------------------------------------------------------------------------------


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load(out_dir: Path) -> Dict[str, Any]:
    runs = _read_jsonl(out_dir / "runs.jsonl")
    ok_uids = {r["run_uid"] for r in runs if r["status"] == "OK"}
    periods = [p for p in _read_jsonl(out_dir / "periods.jsonl") if p.get("run_uid") in ok_uids]
    replans = [p for p in _read_jsonl(out_dir / "replans.jsonl") if p.get("run_uid") in ok_uids]
    return {"runs": runs, "periods": periods, "replans": replans}


def _cell_key(rec: Dict[str, Any]) -> Tuple[float, str]:
    return (rec["cell"]["rho"], rec["cell"]["tightness"])


def _by_history(periods: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[int, Dict[str, Any]]]:
    out: Dict[Tuple[str, str], Dict[int, Dict[str, Any]]] = {}
    for p in periods:
        slot = out.setdefault((p["history_id"], p["arm"]), {})
        if p["period_index"] in slot:
            raise ValueError(f"duplicate period {p['period_index']} for {p['history_id']} {p['arm']}")
        slot[p["period_index"]] = p
    return out


# --- Primary analysis (§5.1-§5.3, §6) -------------------------------------------------------------


def paired_deltas(periods: List[Dict[str, Any]], arm: str, base: str) -> Dict[str, Any]:
    """Per included history: paired differences in percentage points over periods with due jobs."""
    table = _by_history(periods)
    histories = sorted({h for h, _ in table})
    strata: Dict[Tuple[float, str], List[List[float]]] = {}
    cells: Dict[str, Tuple[float, str]] = {}
    excluded_histories: List[Dict[str, str]] = []
    empty_periods = 0
    for h in histories:
        a, b = table.get((h, arm)), table.get((h, base))
        if a is None or b is None:
            excluded_histories.append({"history_id": h, "missing_arm": arm if a is None else base})
            continue
        if set(a) != set(b):
            raise ValueError(f"{h}: {arm} and {base} report different periods")
        deltas = []
        for w in sorted(a):
            if a[w]["due_in_period"] != b[w]["due_in_period"]:
                raise ValueError(f"{h} period {w}: due counts differ between arms; the stream is not shared")
            if a[w]["due_in_period"] == 0:
                empty_periods += 1
                continue
            deltas.append(100.0 * (a[w]["on_time_rate"] - b[w]["on_time_rate"]))
        cell = _cell_key(a[min(a)])
        cells[h] = cell
        strata.setdefault(cell, []).append(deltas)
    return {"strata": strata, "cells": cells, "excluded_histories": excluded_histories,
            "empty_periods_excluded": empty_periods}


def qit_failure_share(runs: List[Dict[str, Any]]) -> Optional[float]:
    solves = failures = 0
    for r in runs:
        if r["arm"] == "QIT" and r["status"] == "OK" and r.get("counts"):
            solves += r["counts"]["replans"]
            failures += r["counts"]["qit_solve_failures"]
    return failures / solves if solves else None


def primary(data: Dict[str, Any], resamples: int = RESAMPLES, planned_histories: int = PLANNED_HISTORIES
            ) -> Dict[str, Any]:
    runs, periods = data["runs"], data["periods"]
    failed_runs = [{"history_id": r["history_id"], "arm": r["arm"], "status": r["status"]}
                   for r in runs if r["status"] != "OK"]
    share = qit_failure_share(runs)
    qit_inconclusive = share is not None and share > QIT_FAILURE_SHARE_LIMIT
    failed_qit = sorted({r["history_id"] for r in runs if r["arm"] == "QIT" and r["status"] != "OK"})
    qit_histories_inconclusive = len(failed_qit) / planned_histories > QIT_HISTORY_EXCLUSION_LIMIT
    k = len(COMPARISONS)
    bonferroni_level = 1.0 - ALPHA / k
    results: Dict[str, Dict[str, Any]] = {}
    for name, arm, base, claim in COMPARISONS:
        d = paired_deltas(periods, arm, base)
        failed_base = sorted({r["history_id"] for r in runs if r["arm"] == base and r["status"] != "OK"})
        dist = cluster_bootstrap(d["strata"], resamples, BOOTSTRAP_SEED)
        low, high = interval(dist, bonferroni_level)
        mean = pooled_mean(c for cl in d["strata"].values() for c in cl)
        reasons = []
        if qit_inconclusive:
            reasons.append(f"QIT_SOLVE_FAILURE share {share:.4f} > {QIT_FAILURE_SHARE_LIMIT}")
        if qit_histories_inconclusive:
            reasons.append(f"{len(failed_qit)} QIT histories failed (> {QIT_HISTORY_EXCLUSION_LIMIT:.1%})")
        if len(failed_base) / planned_histories > BASELINE_EXCLUSION_LIMIT:
            reasons.append(f"{len(failed_base)} baseline histories excluded (> {BASELINE_EXCLUSION_LIMIT:.1%})")
        results[name] = {
            "arm": arm, "baseline": base, "claim": claim, "mean_pp": mean,
            "histories": sum(len(v) for v in d["strata"].values()),
            "periods": sum(len(c) for v in d["strata"].values() for c in v),
            "empty_periods_excluded": d["empty_periods_excluded"],
            "excluded_histories": d["excluded_histories"], "failed_baseline_histories": failed_base,
            "p_value": bootstrap_p_value(dist),
            "bonferroni_interval_pp": [low, high], "bonferroni_level": bonferroni_level,
            "inconclusive_reasons": reasons,
        }
    rejected = holm({n: r["p_value"] for n, r in results.items()})
    for name, r in results.items():
        r["holm_rejected"] = rejected[name]
        if r["inconclusive_reasons"]:
            r["verdict"] = "INCONCLUSIVE"
        elif rejected[name] and r["mean_pp"] is not None and r["mean_pp"] > 0:
            r["verdict"] = "QIT_HIGHER"
        elif rejected[name] and r["mean_pp"] is not None and r["mean_pp"] < 0:
            r["verdict"] = "QIT_LOWER"  # reported as a separate finding (§5.3)
        else:
            r["verdict"] = "NOT_REJECTED"
        low = r["bonferroni_interval_pp"][0]
        if low is None:
            r["magnitude"] = None
        elif low >= PRACTICAL_THRESHOLD_PP:
            r["magnitude"] = "ABOVE_PRACTICAL_THRESHOLD"
        else:
            r["magnitude"] = "BELOW_PRACTICAL_THRESHOLD_OR_NOT_POSITIVE"
        lo, hi = r["bonferroni_interval_pp"]
        r["interval_contains_zero_despite_holm"] = bool(
            rejected[name] and lo is not None and hi is not None and lo <= 0 <= hi)
    return {"comparisons": results, "claims": claim_verdicts(results), "qit_solve_failure_share": share,
            "failed_qit_histories": failed_qit, "failed_runs": failed_runs, "resamples": resamples, "bootstrap_seed": BOOTSTRAP_SEED}


def claim_verdicts(results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """§5.3 table."""
    c1, c2, c3 = results["C1"], results["C2"], results["C3"]
    if "INCONCLUSIVE" in (c1["verdict"], c2["verdict"]):
        h1, which = "INCONCLUSIVE", [n for n, r in (("C1", c1), ("C2", c2)) if r["verdict"] == "INCONCLUSIVE"]
    else:
        wins = [n for n, r in (("C1", c1), ("C2", c2)) if r["verdict"] == "QIT_HIGHER"]
        h1 = {2: "SUPPORTED", 1: "PARTIALLY_SUPPORTED", 0: "NOT_SUPPORTED"}[len(wins)]
        which = wins
    if c3["verdict"] == "INCONCLUSIVE":
        h2 = "INCONCLUSIVE"
    else:
        h2 = "SUPPORTED" if c3["verdict"] == "QIT_HIGHER" else "NOT_SUPPORTED"
    return {"H1": {"verdict": h1, "comparisons": which}, "H2": {"verdict": h2}}


# --- Secondary metrics (§5.4, descriptive) --------------------------------------------------------


def _metric(rec: Dict[str, Any], name: str) -> Optional[float]:
    if name == "rush_on_time_rate":
        return rec["rush_on_time"] / rec["rush_due"] if rec.get("rush_due") else None
    if name == "utilization_incl_setup":  # P2: realized use with setup, secondary only (§5.4)
        if rec.get("utilization") is None or rec.get("setup_time_total") is None:
            return None
        return float(rec["utilization"]) + float(rec["setup_time_total"]) / (MACHINE_COUNT * PERIOD_MINUTES)
    value = rec.get(name)
    return None if value is None else float(value)


def wip_slope(recs: Dict[int, Dict[str, Any]]) -> Optional[float]:
    """Least-squares slope of ``wip_end`` (open jobs at period end) per counted week; P15, §5.4."""
    points = [(w, float(r["wip_end"])) for w, r in sorted(recs.items()) if r.get("wip_end") is not None]
    if len(points) < 2:
        return None
    xbar = sum(x for x, _ in points) / len(points)
    ybar = sum(y for _, y in points) / len(points)
    sxx = sum((x - xbar) ** 2 for x, _ in points)
    return sum((x - xbar) * (y - ybar) for x, y in points) / sxx


def wip_trend(data: Dict[str, Any], resamples: int = RESAMPLES) -> Dict[str, Any]:
    """Per cell x arm: mean weekly open-job slope over histories, with a 95% cluster bootstrap interval.

    Descriptive only (§5.4): it shows the near-saturation cell (rho 0.90, loose) where open jobs can keep
    growing through the counted weeks (P15 calibration decision, §3.5). It supports no claim.
    """
    slopes: Dict[Tuple[Tuple[float, str], str], List[float]] = {}
    for (h, arm), recs in _by_history(data["periods"]).items():
        slope = wip_slope(recs)
        if slope is not None:
            slopes.setdefault((_cell_key(recs[min(recs)]), arm), []).append(slope)
    out: Dict[str, Any] = {}
    for (cell, arm), values in sorted(slopes.items(), key=lambda kv: repr(kv[0])):
        dist = cluster_bootstrap({cell: [[v] for v in values]}, resamples, BOOTSTRAP_SEED)
        low, high = interval(dist, 0.95)
        out.setdefault(f"rho={cell[0]:.2f}|tightness={cell[1]}", {})[arm] = {
            "mean_slope_per_week": sum(values) / len(values), "ci95": [low, high], "histories": len(values)}
    return out


def secondary(data: Dict[str, Any], resamples: int = RESAMPLES) -> Dict[str, Any]:
    table = _by_history(data["periods"])
    out: Dict[str, Any] = {"metrics": {}, "per_cell_primary": {}, "replans": {},
                           "wip_trend": wip_trend(data, resamples)}
    for arm in ARMS:
        for metric in SECONDARY_METRICS:
            strata: Dict[Tuple[float, str], List[List[float]]] = {}
            for (h, a), recs in table.items():
                if a != arm:
                    continue
                values = [v for v in (_metric(recs[w], metric) for w in sorted(recs)) if v is not None]
                if values:
                    strata.setdefault(_cell_key(recs[min(recs)]), []).append(values)
            if not strata:
                continue
            dist = cluster_bootstrap(strata, resamples, BOOTSTRAP_SEED)
            low, high = interval(dist, 0.95)
            out["metrics"].setdefault(arm, {})[metric] = {
                "mean": pooled_mean(c for v in strata.values() for c in v), "ci95": [low, high]}
    for name, arm, base, _ in COMPARISONS:
        d = paired_deltas(data["periods"], arm, base)
        for cell, clusters in sorted(d["strata"].items(), key=lambda kv: repr(kv[0])):
            dist = cluster_bootstrap({cell: clusters}, resamples, BOOTSTRAP_SEED)
            low, high = interval(dist, 0.95)
            out["per_cell_primary"].setdefault(name, {})[f"rho={cell[0]:.2f}|tightness={cell[1]}"] = {
                "mean_pp": pooled_mean(clusters), "ci95_pp": [low, high], "histories": len(clusters)}
    for arm in ARMS:
        reps = [r for r in data["replans"] if r["arm"] == arm and r["status"] != "EMPTY"]
        if not reps:
            continue
        secs = sorted(r["solve_seconds"] for r in reps)
        jobs = sorted(r["open_jobs"] for r in reps)
        rss = [r["peak_rss_mib"] for r in reps if r.get("peak_rss_mib") is not None]

        def counts(key: str) -> Dict[str, int]:
            c: Dict[str, int] = {}
            for r in reps:
                c[str(r.get(key))] = c.get(str(r.get(key)), 0) + 1
            return dict(sorted(c.items()))

        out["replans"][arm] = {
            "calls": len(reps), "status": counts("status"), "solution_source": counts("solution_source"),
            "solver_status": counts("solver_status"), "warm_start_status": counts("warm_start_status"),
            "warm_start_fallback_reason": counts("warm_start_fallback_reason"),
            "trigger": counts("trigger"),
            "solve_seconds": {"median": quantile(secs, 0.5), "p95": quantile(secs, 0.95), "max": secs[-1]},
            "open_jobs": {"median": quantile(jobs, 0.5), "max": jobs[-1]},
            "peak_rss_mib_max": max(rss) if rss else None,
        }
    return out


# --- Report ---------------------------------------------------------------------------------------


def _fmt(x: Optional[float], digits: int = 2) -> str:
    return "—" if x is None else f"{x:.{digits}f}"


def render_markdown(result: Dict[str, Any]) -> str:
    p = result["primary"]
    lines = [
        "# SP (#507) analiz çıktısı",
        "",
        "Yalnız sentetik veri ve **vekil** taban. Gerçek şirket değeri iddiası yasaktır (protokol §2).",
        "",
        "| Karşılaştırma | Ortalama fark (puan) | Bonferroni eşzamanlı %95 GA | p | Holm | Hüküm | Büyüklük |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, r in p["comparisons"].items():
        lo, hi = r["bonferroni_interval_pp"]
        lines.append(f"| {name}: QIT − {r['baseline']} vekili | {_fmt(r['mean_pp'])} | [{_fmt(lo)}, {_fmt(hi)}] | "
                     f"{_fmt(r['p_value'], 4)} | {'ret' if r['holm_rejected'] else 'ret yok'} | {r['verdict']} | "
                     f"{r['magnitude']} |")
    lines += ["", f"- H1: **{p['claims']['H1']['verdict']}** {p['claims']['H1']['comparisons']}",
              f"- H2: **{p['claims']['H2']['verdict']}**",
              f"- `QIT_SOLVE_FAILURE` payı: {_fmt(p['qit_solve_failure_share'], 4)}",
              f"- Başarısız koşular: {len(p['failed_runs'])}", ""]
    return "\n".join(lines) + "\n"


def analyze(out_dir: Path, resamples: int = RESAMPLES) -> Dict[str, Any]:
    data = load(out_dir)
    return {"primary": primary(data, resamples), "secondary": secondary(data, resamples),
            "runs": len(data["runs"]), "periods": len(data["periods"]), "replans": len(data["replans"])}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--resamples", type=int, default=RESAMPLES)
    args = parser.parse_args(argv)
    result = analyze(args.out_dir, args.resamples)
    (args.out_dir / "analysis.json").write_text(json.dumps(result, indent=1, sort_keys=True), encoding="utf-8")
    (args.out_dir / "analysis.md").write_text(render_markdown(result), encoding="utf-8")
    sys.stdout.write(render_markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
