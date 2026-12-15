"""#460 pre-registered run: analysis of H1 (search entry) and H2 (on-time gain over the better rule).

Pre-registration: docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md §5. Confirmatory family of four
hypotheses (H1 and H2, each for m=3 and m=6), Bonferroni at family alpha 0.05 (0.0125 each):

- H1_m: share of instances whose warm CP-SAT arm returned its own search result
  (``solution_source == "CP_SAT_SEARCH"``). Two-sided 98.75% Clopper-Pearson interval;
  SUPPORTED when its lower bound is at least 0.80.
- H2_m: mean of d = r(CP-SAT) - r(better of EDD, SPT), r = on-time share; a failed CP-SAT arm counts
  r = 0 and every instance counts (a fallback gives d = 0). Paired percentile bootstrap stratified by
  cell, 10 000 resamples, seed 460, two-sided 98.75%; SUPPORTED when its lower bound is above 0.
  Rule-arm failures are excluded and listed; more than 1% excluded (2 of 160) makes H2 INCONCLUSIVE.

Everything else is descriptive and supports no claim. Synthetic data only.

The analysis runs at the seal commit or in a tree whose sealed files hash to the seal (protocol §8,
§10): ``main`` refuses to analyse otherwise, and every record's ``instance_sha256`` is compared with
the sealed value (structural check).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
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
    sha256_file,
    stratified_bootstrap_ci,
)
from scripts.run_460_route_setup_search import (  # noqa: E402
    MACHINE_COUNTS,
    iter_specs,
    load_seal,
    sealed_file_hashes,
)

FAMILY_ALPHA = 0.05
FAMILY_SIZE = 4  # H1 and H2, each for m=3 and m=6
ALPHA_EACH = FAMILY_ALPHA / FAMILY_SIZE
H1_THRESHOLD = 0.80
PRACTICAL_THRESHOLD = 0.05  # 5 percentage points (R2/R3 practical threshold); size label only
MAX_EXCLUDED_FRACTION = 0.01
DESCRIPTIVE_ALPHA = 0.05
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 460
RULES = ("EDD", "SPT")


# --- Exact binomial interval ----------------------------------------------------------------------


def _binom_sf(x: int, n: int, p: float) -> float:
    """P(X >= x) for X ~ Binomial(n, p)."""
    if x <= 0:
        return 1.0
    if x > n:
        return 0.0
    return min(1.0, sum(math.comb(n, k) * p ** k * (1.0 - p) ** (n - k) for k in range(x, n + 1)))


def _binom_cdf(x: int, n: int, p: float) -> float:
    """P(X <= x) for X ~ Binomial(n, p)."""
    if x < 0:
        return 0.0
    if x >= n:
        return 1.0
    return min(1.0, sum(math.comb(n, k) * p ** k * (1.0 - p) ** (n - k) for k in range(0, x + 1)))


def clopper_pearson(x: int, n: int, alpha: float) -> Tuple[float, float]:
    """Two-sided exact (Clopper-Pearson) interval for a binomial share, by bisection."""
    if n <= 0:
        raise ValueError("n must be positive")

    def solve(f, target: float) -> float:  # f increasing in p
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2.0
            if f(mid) < target:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    lower = 0.0 if x == 0 else solve(lambda p: _binom_sf(x, n, p), alpha / 2.0)
    upper = 1.0 if x == n else solve(lambda p: 1.0 - _binom_cdf(x, n, p), 1.0 - alpha / 2.0)
    return lower, upper


# --- Per-instance quantities ----------------------------------------------------------------------


def _tardy(record: Dict[str, Any], arm: str) -> Optional[int]:
    result = record["arms"][arm]
    if result.get("status") != "OK" or result.get("validation_status", "VALID") != "VALID":
        return None
    return result["tardy_jobs_count"]


def searched(record: Dict[str, Any]) -> bool:
    """H1 event: the warm CP-SAT arm returned a valid schedule from its own search."""
    cp = record["arms"]["CP_SAT"]
    return _tardy(record, "CP_SAT") is not None and cp.get("solution_source") == "CP_SAT_SEARCH"


def rate(record: Dict[str, Any], arm: str) -> Optional[float]:
    """On-time share; a failed CP-SAT arm counts 0, a failed rule arm is None (excluded)."""
    tardy = _tardy(record, arm)
    if tardy is None:
        return 0.0 if arm == "CP_SAT" else None
    return (record["n"] - tardy) / record["n"]


def gain(record: Dict[str, Any]) -> Optional[float]:
    """d = r(CP-SAT) - r(better rule); None when a rule arm failed."""
    rules = [rate(record, r) for r in RULES]
    if any(v is None for v in rules):
        return None
    return rate(record, "CP_SAT") - max(rules)


def _guard_estimate_mib(check: Dict[str, Any]) -> Optional[float]:
    """The size-guard estimate for the worker count CP-SAT actually used."""
    if not check:
        return None
    single = check.get("route_setup_single_worker") or {}
    multi = check.get("route_setup_multi_worker") or {}
    if single and single.get("outside_calibrated_region") is None and not single.get("exceeds"):
        return single.get("estimated_peak_address_space_mib")
    if multi and multi.get("exceeds"):
        return multi.get("single_worker_estimate_mib")
    return check.get("estimated_peak_address_space_mib")


# --- Analysis --------------------------------------------------------------------------------------


def coverage(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    planned = {s["instance_id"] for s in iter_specs()}
    seen = {r["instance_id"] for r in records}
    return {"planned": len(planned), "recorded": len(seen & planned),
            "missing": sorted(planned - seen), "unexpected": sorted(seen - planned)}


def _planned(m: Optional[int] = None) -> List[str]:
    return [s["instance_id"] for s in iter_specs() if m is None or s["m"] == m]


def h1(records: Sequence[Dict[str, Any]], m: int) -> Dict[str, Any]:
    """Denominator: the planned instances of the stratum; a missing record is not a search (§5.2)."""
    planned = set(_planned(m))
    group = [r for r in records if r["instance_id"] in planned]
    x = sum(1 for r in group if searched(r))
    low, high = clopper_pearson(x, len(planned), ALPHA_EACH)
    return {"m": m, "instances": len(planned), "recorded": len(group), "searched": x, "share": x / len(planned),
            "ci_98_75": [low, high], "threshold": H1_THRESHOLD,
            "verdict": "SUPPORTED" if low >= H1_THRESHOLD else "NOT_SUPPORTED"}


def h2(records: Sequence[Dict[str, Any]], m: int, resamples: int) -> Dict[str, Any]:
    planned = _planned(m)
    by_id = {r["instance_id"]: r for r in records}
    group = [by_id[i] for i in planned if i in by_id]
    pairs = [(r["cell"], gain(r)) for r in group if gain(r) is not None]
    excluded = [{"instance_id": r["instance_id"],
                 "reason": f"rule failed: {[a for a in RULES if rate(r, a) is None]}"}
                for r in group if gain(r) is None]
    excluded += [{"instance_id": i, "reason": "missing record"} for i in planned if i not in by_id]
    out: Dict[str, Any] = {"m": m, "instances": len(pairs), "excluded": excluded}
    if not pairs:
        out["verdict"] = "INCONCLUSIVE"
        return out
    low, high = stratified_bootstrap_ci(pairs, ALPHA_EACH, resamples=resamples, seed=BOOTSTRAP_SEED)
    values = [v for _, v in pairs]
    out.update({
        "mean": _mean(values), "ci_98_75": [low, high],
        "improved": sum(1 for v in values if v > 0), "worse": sum(1 for v in values if v < 0),
    })
    # Fraction over all 160 planned instances: rule failures plus missing records (§5.2).
    all_planned = _planned()
    recorded = {r["instance_id"]: r for r in records}
    excluded_all = sum(1 for i in all_planned if i not in recorded or gain(recorded[i]) is None)
    if excluded_all / len(all_planned) > MAX_EXCLUDED_FRACTION:
        out["verdict"] = "INCONCLUSIVE"
    else:
        out["verdict"] = "SUPPORTED" if low > 0 else "NOT_SUPPORTED"
    if out["verdict"] == "SUPPORTED":
        out["size_label"] = ("above the 5-point practical threshold" if low >= PRACTICAL_THRESHOLD
                             else "positive but below the 5-point practical threshold")
    return out


def seal_check(seal: Dict[str, Any], current_sealed_files: Dict[str, str]) -> Dict[str, Any]:
    """Do the protocol, runner, analysis, generators and imported helpers hash to the seal (§10)?"""
    sealed = seal.get("sealed_file_sha256", {})
    differing = sorted(k for k in set(sealed) | set(current_sealed_files) if sealed.get(k) != current_sealed_files.get(k))
    return {"status": "MATCH" if not differing else "MISMATCH", "differing": differing}


def structural_checks(records: Sequence[Dict[str, Any]],
                      sealed_instances: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Pre-registered checks (protocol §5.3); expected to be empty, every entry is listed."""
    worse, not_applied, failed, hash_mismatch = [], [], [], []
    for r in records:
        if sealed_instances is not None and r.get("instance_sha256") != sealed_instances.get(r["instance_id"]):
            hash_mismatch.append({"instance_id": r["instance_id"], "recorded": r.get("instance_sha256"),
                                  "sealed": sealed_instances.get(r["instance_id"])})
        cp = r["arms"]["CP_SAT"]
        if _tardy(r, "CP_SAT") is None:
            failed.append({"instance_id": r["instance_id"], "error": cp.get("error")})
        info = cp.get("warm_start") or {}
        if cp.get("status") == "OK" and (info.get("status") != "APPLIED"
                                         or info.get("hinted_variables") != info.get("model_variables")):
            not_applied.append({"instance_id": r["instance_id"], "warm_start": info})
        d = gain(r)
        if d is not None and d < 0:
            worse.append({"instance_id": r["instance_id"], "gain": d})
    return {"cp_sat_failed": failed, "warm_start_not_applied_or_incomplete": not_applied,
            "cp_sat_worse_than_better_rule": worse,
            "instance_sha256_mismatch": hash_mismatch if sealed_instances is not None else "NOT_CHECKED"}


def describe(records: Sequence[Dict[str, Any]], resamples: int) -> Dict[str, Any]:
    cps = [r["arms"]["CP_SAT"] for r in records]
    checks = [cp.get("model_size_check") or {} for cp in cps]
    searched_records = [r for r in records if searched(r)]
    cond = [(r["cell"], gain(r)) for r in searched_records if gain(r) is not None]
    out: Dict[str, Any] = {
        "instances": len(records),
        "solution_source": dict(sorted(Counter(cp.get("solution_source") or "NONE" for cp in cps).items())),
        "fallback_reason": dict(sorted(Counter(cp.get("warm_start_fallback_reason") or "-" for cp in cps).items())),
        "outside_calibrated_region": dict(sorted(Counter(
            ((c.get("route_setup_single_worker") or {}).get("outside_calibrated_region") or "-") for c in checks
            if c.get("route_setup_single_worker")).items())),
        "worker_downgrade": sum(1 for c in checks if c.get("worker_downgrade")),
        "solver_status": dict(sorted(Counter(cp.get("solver_status") or cp.get("error") or "?" for cp in cps).items())),
        "tie_breaker_status": dict(sorted(Counter(cp.get("tie_breaker_status") or "-" for cp in cps).items())),
        "proven_optimal": sum(1 for cp in cps if cp.get("is_optimal")),
        "mean_on_time": {arm: _mean([v for v in (rate(r, arm) for r in records) if v is not None])
                         for arm in ("EDD", "SPT", "CP_SAT")},
        "mean_cp_sat_seconds": _mean([cp["seconds"] for cp in cps if isinstance(cp.get("seconds"), (int, float))]),
    }
    for rule in RULES:
        pairs = [(r["cell"], rate(r, "CP_SAT") - rate(r, rule)) for r in records if rate(r, rule) is not None]
        out[f"gain_vs_{rule}"] = _ci(pairs, resamples)
    out["gain_given_search"] = _ci(cond, resamples)
    out["improved_given_search"] = sum(1 for _, v in cond if v > 0)
    ratios = []
    for r, check in zip(records, checks):
        est = _guard_estimate_mib(check)
        peak = (r.get("proc") or {}).get("vm_peak_kib")
        if searched(r) and isinstance(est, (int, float)) and isinstance(peak, (int, float)) and peak > 0:
            ratios.append(est / (peak / 1024.0))
    peaks = [(r.get("proc") or {}).get("vm_peak_kib") for r in records]
    peaks = [p for p in peaks if isinstance(p, (int, float))]
    ratios.sort()
    out["guard_estimate_to_vm_peak_given_search"] = {
        "instances": len(ratios), "min": ratios[0] if ratios else None,
        "median": statistics.median(ratios) if ratios else None}
    out["max_vm_peak_mib"] = max(peaks) / 1024.0 if peaks else None
    loads = [r.get("loadavg_1m_before") for r in records if isinstance(r.get("loadavg_1m_before"), (int, float))]
    out["loadavg_1m_before"] = {"min": min(loads), "median": statistics.median(loads), "max": max(loads)} if loads else None
    return out


def _ci(pairs: List[Tuple[str, float]], resamples: int) -> Dict[str, Any]:
    if not pairs:
        return {"n": 0, "mean": None, "ci95": None}
    low, high = stratified_bootstrap_ci(pairs, DESCRIPTIVE_ALPHA, resamples=resamples, seed=BOOTSTRAP_SEED)
    return {"n": len(pairs), "mean": _mean([v for _, v in pairs]), "ci95": [low, high]}


def analyze(records: Sequence[Dict[str, Any]], resamples: int = BOOTSTRAP_RESAMPLES,
            seal: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    by_cell: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_cell[r["cell"]].append(r)
    return {
        "run": "460-route-setup-search",
        "coverage": coverage(records),
        "family": {"alpha": FAMILY_ALPHA, "size": FAMILY_SIZE, "alpha_each": ALPHA_EACH, "correction": "Bonferroni"},
        "h1": {f"m={m}": h1(records, m) for m in MACHINE_COUNTS},
        "h2": {f"m={m}": h2(records, m, resamples) for m in MACHINE_COUNTS},
        "structural_checks": structural_checks(records, seal["instance_sha256"] if seal is not None else None),
        "descriptive_overall": describe(records, resamples),
        "descriptive_by_cell": {cell: describe(rs, resamples) for cell, rs in sorted(by_cell.items())},
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("results", type=Path)
    parser.add_argument("--resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    args = parser.parse_args(argv)
    seal = load_seal()
    check = seal_check(seal, sealed_file_hashes())
    if check["status"] != "MATCH":
        print(f"SEAL_CHECK_FAILED: files differ from the seal: {check['differing']}; "
              "run the analysis at the seal commit (protocol §8, §10)", file=sys.stderr)
        return 2
    records = load_records(args.results)
    report = analyze(records, args.resamples, seal=seal)
    report["seal_check"] = check
    report["results_sha256"] = sha256_file(args.results)
    print(json.dumps(report, sort_keys=True, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
