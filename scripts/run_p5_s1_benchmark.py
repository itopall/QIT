#!/usr/bin/env python3
"""QIT P5/S1: alt-süreç duman benchmark çalıştırıcısı (CP-SAT + klasik; small+medium, 3 seed, 2 tekrar, 0.5 s)."""
import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver.p5_benchmark import (  # noqa: E402
    export_csv, export_json, generate_markdown_report, run_p5_benchmark,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--repetitions", type=int, default=2)
    args = ap.parse_args()
    out = Path(args.out_dir)
    res = run_p5_benchmark(repetitions=args.repetitions)
    export_json(res, out / "p5_s1_benchmark_smoke.json")
    export_csv(res["results"], out / "p5_s1_benchmark_smoke.csv")
    (out / "p5_s1_benchmark_smoke.md").write_text(generate_markdown_report(res), encoding="utf-8")
    print(f"Koşu kaydı: {res['summary']['total_runs']} · süre: {res['metadata']['suite_wall_seconds']} s")
    print(f"Tekrarlanabilirlik: {res['repeatability']['identical_status_and_objective']}/"
          f"{res['repeatability']['pairs_compared']} özdeş")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
