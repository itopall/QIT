#!/usr/bin/env python3
"""QIT P5/S2-d: quantum_local / adaptive_lns / lns_qaoa alt-süreç duman benchmark çalıştırıcısı (hafif; ağır deney değil)."""
import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver.p5_ext_benchmark import (  # noqa: E402
    DEFAULT_RLIMIT_AS_MB, DEFAULT_TIMEOUT_SECONDS, export_csv, export_json, generate_markdown_report, run_ext_benchmark,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--repetitions", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="süreç timeout (s); üst sınır 120")
    ap.add_argument("--rlimit-as-mb", type=float, default=DEFAULT_RLIMIT_AS_MB)
    args = ap.parse_args()
    out = Path(args.out_dir)
    res = run_ext_benchmark(repetitions=args.repetitions, timeout_seconds=args.timeout, rlimit_as_mb=args.rlimit_as_mb)
    export_json(res, out / "p5_s2d_ext_benchmark_smoke.json")
    export_csv(res["results"], out / "p5_s2d_ext_benchmark_smoke.csv")
    (out / "p5_s2d_ext_benchmark_smoke.md").write_text(generate_markdown_report(res), encoding="utf-8")
    print(f"Koşu kaydı: {res['summary']['total_runs']} · süre: {res['metadata']['suite_wall_seconds']} s")
    print(f"Tekrarlanabilirlik: {res['repeatability']['identical_status_and_objective']}/"
          f"{res['repeatability']['pairs_compared']} özdeş · OPTIMAL-uyuşmazlık: "
          f"{len(res['reference_comparison']['optimal_claim_mismatches'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
