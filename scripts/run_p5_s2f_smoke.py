#!/usr/bin/env python3
"""QIT P5/S2-f: classical_heuristic + adaptive_lns_matched dahil küçük alt-süreç duman koşusu (≤2 dk; 720 koşuluk ağır deney DEĞİL).

Örnek kimlikleri S2-e manifestiyle aynıdır (``p5_s2e_design.instance_id``).
"""
import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver import p5_ext_benchmark as ext  # noqa: E402
from qit_solver import p5_s2e_design as d  # noqa: E402


def smoke_groups(seeds=(42, 101)):
    def cfgs(tier, n, band, group):
        return [ext.ExtInstanceConfig(d.instance_id(tier, s), group, n, band, s) for s in seeds]
    core = ("cp_sat", "classical_heuristic", "adaptive_lns", "adaptive_lns_matched", "lns_qaoa")
    return {
        "A_core_med": {"instances": cfgs("core_med", 10, "MED", "A_core_med"), "solvers": core},
        # n=4: LNS kolları NOT_APPLICABLE olarak kaydedilir (çözücü çalıştırılmaz).
        "small_low": {"instances": cfgs("small_low", 4, "LOW", "small_low"),
                      "solvers": ("cp_sat", "classical_heuristic", "quantum_local", "adaptive_lns_matched")},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--repetitions", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=ext.DEFAULT_TIMEOUT_SECONDS)
    args = ap.parse_args()
    out = Path(args.out_dir)
    res = ext.run_ext_benchmark(groups=smoke_groups(), repetitions=args.repetitions, timeout_seconds=args.timeout)
    res["metadata"]["title"] = "QIT P5/S2-f: classical_heuristic + adaptive_lns_matched alt-süreç duman koşusu (S2-e kimlikleriyle)"
    ext.export_json(res, out / "p5_s2f_smoke.json")
    ext.export_csv(res["results"], out / "p5_s2f_smoke.csv")
    (out / "p5_s2f_smoke.md").write_text(ext.generate_markdown_report(res), encoding="utf-8")
    print(f"Koşu kaydı: {res['summary']['total_runs']} · süre: {res['metadata']['suite_wall_seconds']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
