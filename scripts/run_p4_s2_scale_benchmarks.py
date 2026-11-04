#!/usr/bin/env python3
"""QIT P4/S2: Runner script for CP-SAT scale, performance, oracle & gap benchmarks."""
import sys
from pathlib import Path

# Add project root to path
repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver.scale_benchmark import (
    export_benchmark_results_csv,
    export_benchmark_results_json,
    generate_benchmark_markdown_report,
    run_scale_benchmark_suite,
)


def main():
    json_path = repo_root / "reports" / "p4_s2_scale_benchmark.json"
    csv_path = repo_root / "reports" / "p4_s2_scale_benchmark.csv"
    md_path = repo_root / "reports" / "p4_s2_scale_benchmark.md"

    print("=" * 70)
    print("QIT P4/S2: Running CP-SAT Scale, Performance & Oracle Benchmarks")
    print("=" * 70)

    results = run_scale_benchmark_suite(profiles=["tight", "standard"])

    export_benchmark_results_json(results, json_path)
    print(f"[✓] Saved JSON evidence: {json_path}")

    export_benchmark_results_csv(results["results"], csv_path)
    print(f"[✓] Saved CSV evidence: {csv_path}")

    md_report = generate_benchmark_markdown_report(results)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_report)
    print(f"[✓] Saved Markdown report: {md_path}")

    summary = results["summary"]
    meta = results["metadata"]
    print("-" * 70)
    print(f"Total benchmark executions: {summary['total_runs']} runs in {meta['suite_wall_time_seconds']}s")
    print(f"Optimal solutions:          {summary['optimal_count']}")
    print(f"Feasible solutions:         {summary['feasible_count']}")
    print(f"Status distribution:        {summary['status_counts']}")
    print(f"Oracle cross-matches:       {summary['oracle_matched']}/{summary['oracle_evaluated']} ({summary.get('oracle_match_rate', 0.0):.1%})")
    print("=" * 70)


if __name__ == "__main__":
    main()
