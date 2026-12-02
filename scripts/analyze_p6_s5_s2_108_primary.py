#!/usr/bin/env python3
"""P6/S5/S2 108 koşu — ön kayıtlı birincil analiz (Issue #197).

Protokol: docs/reports/P6_S5_S2_108_RUN_PROTOCOL.md §3.
- Örnekleme birimi: problem örneği (27). İki çözücü tohumu örnek içinde ortalanır.
- Birincil metrik: gap_i = (mean_seed(cost_LNS) - mean_seed(cost_CPSAT)) / mean_seed(cost_CPSAT),
  yalnız iki çözücünün iki tohumda da VALID olduğu örneklerde.
- Belirsizlik: örnek düzeyinde eşleşmiş bootstrap, 10 000 yeniden örnekleme, yüzdelik 95%,
  tohum 20261202.
- Eşik: üst 95% sınır <= 0.01 ise SUPPORTED, değilse NOT_SUPPORTED.

Yalnız okuma yapar; çözücü veya ağ çalıştırmaz.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

import numpy as np

CP_SAT = "cp_sat"
LNS = "adaptive_lns_matched"
BOOTSTRAP_SEED = 20261202
BOOTSTRAP_RESAMPLES = 10_000
NON_INFERIORITY_MARGIN = 0.01


def analyze(result: Dict[str, Any]) -> Dict[str, Any]:
    records: List[Dict[str, Any]] = result["records"]
    by: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    profile_of: Dict[str, str] = {}
    for r in records:
        by[r["problem_id"]][r["solver"]].append(r)
        profile_of[r["problem_id"]] = r["difficulty_profile"]

    gaps: Dict[str, float] = {}
    excluded: List[str] = []
    per_instance: List[Dict[str, Any]] = []
    for pid in sorted(by):
        s = by[pid]
        ok = all(
            len(s[k]) == 2 and all(x["validation_status"] == "VALID" for x in s[k]) for k in (CP_SAT, LNS)
        )
        if not ok:
            excluded.append(pid)
            continue
        c_cp = float(np.mean([x["cost"] for x in s[CP_SAT]]))
        c_lns = float(np.mean([x["cost"] for x in s[LNS]]))
        gaps[pid] = (c_lns - c_cp) / c_cp
        per_instance.append(
            {
                "problem_id": pid,
                "profile": profile_of[pid],
                "cpsat_mean_cost": c_cp,
                "lns_mean_cost": c_lns,
                "gap": gaps[pid],
                "cpsat_all_proven_optimal": all(x["proof_status"] == "PROVEN_OPTIMAL" for x in s[CP_SAT]),
            }
        )

    g = np.array([gaps[k] for k in sorted(gaps)], dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    idx = rng.integers(0, len(g), size=(BOOTSTRAP_RESAMPLES, len(g)))
    boot = g[idx].mean(axis=1)
    lo, hi = (float(v) for v in np.percentile(boot, [2.5, 97.5]))

    by_profile: Dict[str, Dict[str, Any]] = {}
    for prof in sorted(set(profile_of.values())):
        vals = [p["gap"] for p in per_instance if p["profile"] == prof]
        by_profile[prof] = {
            "n": len(vals),
            "mean_gap": float(np.mean(vals)) if vals else None,
            "nonzero": int(np.count_nonzero(vals)),
        }

    return {
        "units": int(len(g)),
        "excluded": excluded,
        "mean_gap": float(g.mean()),
        "ci95": [lo, hi],
        "nonzero_gap_count": int(np.count_nonzero(g)),
        "verdict": "SUPPORTED" if hi <= NON_INFERIORITY_MARGIN else "NOT_SUPPORTED",
        "by_profile_descriptive": by_profile,
        "per_instance": per_instance,
        "bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": BOOTSTRAP_RESAMPLES, "method": "percentile"},
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P6/S5/S2 108 koşu ön kayıtlı birincil analiz")
    parser.add_argument("benchmark_json", type=Path)
    args = parser.parse_args(argv)
    result = json.loads(args.benchmark_json.read_text(encoding="utf-8"))
    print(json.dumps(analyze(result), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
