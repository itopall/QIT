#!/usr/bin/env python3
"""QIT P5/S3-a: 80 koşuluk eşleştirilmiş pilot. Önce preflight; BLOCKED ise pilot ÇALIŞTIRILMAZ."""
import argparse
import csv
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from qit_solver import p5_ext_benchmark as ext  # noqa: E402
from qit_solver import p5_s3a_pilot as p  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default=str(repo_root / "reports"))
    ap.add_argument("--smoke", default=str(repo_root / "reports" / "p5_s2f_smoke.json"), help="süre/bellek tahmini için ölçülmüş S2-f kaydı")
    ap.add_argument("--timeout", type=float, default=ext.DEFAULT_TIMEOUT_SECONDS)
    ap.add_argument("--preflight-only", action="store_true")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    matrix = p.build_matrix()
    smoke = json.loads(Path(args.smoke).read_text(encoding="utf-8"))["results"]
    pf = p.preflight(matrix, smoke)
    pf["unsupported_cells"] = p.unsupported_cells(matrix)
    print(f"Preflight: {pf['decision']} · tahmini {pf['estimate']['conservative_seconds']} s · engeller: {pf['blockers'] or 'yok'}")
    if pf["decision"] != "RUN" or args.preflight_only:
        rep = p.blocked_report(pf, matrix)
        if pf["decision"] == "RUN":
            rep["status"] = "PREFLIGHT_ONLY"
    else:
        rep = p.run_pilot(pf, matrix, timeout_seconds=args.timeout)
    stem = out / "p5_s3a_pilot"
    stem.with_suffix(".json").write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    if rep["results"]:
        ext.export_csv(rep["results"], stem.with_suffix(".csv"))
    stem.with_suffix(".md").write_text(p.generate_markdown(rep), encoding="utf-8")
    print(f"Durum: {rep['status']} · kayıt: {len(rep['results'])}")
    return 0 if rep["status"] in ("COMPLETED", "PREFLIGHT_ONLY", "BLOCKED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
