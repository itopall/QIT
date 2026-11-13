#!/usr/bin/env python3
"""QIT P5/S2-b: kaynak atama alt-süreç duman benchmark çalıştırıcısı (small, 3 seed, 2 tekrar, 0.5 s; CP-SAT + klasik)."""
import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver.p5_ra_benchmark import (  # noqa: E402
    export_csv, export_json, generate_markdown_report, run_ra_benchmark,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--repetitions", type=int, default=2)
    args = ap.parse_args()
    out = Path(args.out_dir)
    res = run_ra_benchmark(repetitions=args.repetitions)
    export_json(res, out / "p5_s2b_ra_benchmark_smoke.json")
    export_csv(res["results"], out / "p5_s2b_ra_benchmark_smoke.csv")
    (out / "p5_s2b_ra_benchmark_smoke.md").write_text(generate_markdown_report(res), encoding="utf-8")
    print(f"Koşu kaydı: {res['summary']['total_runs']} · süre: {res['metadata']['suite_wall_seconds']} s")
    print(f"Tekrarlanabilirlik: {res['repeatability']['identical_status_and_objective']}/"
          f"{res['repeatability']['pairs_compared']} özdeş · OPTIMAL-uyuşmazlık: "
          f"{len(res['reference_comparison']['optimal_claim_mismatches'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
