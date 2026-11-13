"""P5/S2-e: manifest üretir ve (isteğe bağlı) ≤2 dk ön doğrulama koşar. Ağır deney ÇALIŞTIRMAZ."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from qit_solver import p5_s2e_design as d  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--manifest-only", action="store_true")
    ap.add_argument("--wall-cap", type=float, default=d.PREVALIDATION_WALL_CAP_SECONDS)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = d.build_manifest()
    (out / "p5_s2e_experiment_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    pre = None
    if not args.manifest_only:
        pre = d.run_prevalidation(wall_cap=min(args.wall_cap, d.PREVALIDATION_WALL_CAP_SECONDS))
        (out / "p5_s2e_prevalidation.json").write_text(json.dumps(pre, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    (out / "p5_s2e_prevalidation.md").write_text(d.generate_markdown(manifest, pre), encoding="utf-8")
    print(f"manifest sha256={manifest['manifest_sha256'][:12]} koşu={manifest['total_planned_runs_excluding_proposed']}")
    if pre:
        print(f"ön doğrulama {pre['suite_wall_seconds']} s, atlanan={pre['skipped']}")
        for f in pre["comparability_audit"]:
            print(f"  {f['level']:4} {f['code']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
