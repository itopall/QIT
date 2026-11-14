#!/usr/bin/env python3
"""P5/S3-d: S3-c çıktılarının salt-okunur bağımsız denetimi. Yalnız reports/p5_s3d_audit.{json,md} yazar."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qit_solver import p5_s3b_readiness as r  # noqa: E402
from qit_solver import p5_s3c_main as m  # noqa: E402
from qit_solver import p5_s3d_audit as a  # noqa: E402

REP = ROOT / "reports"


def main() -> int:
    head, recs, keys = a.load_checkpoint(REP / "p5_s3c_checkpoint.jsonl")
    man = r.load_manifest(REP / "p5_s2e_experiment_manifest.json")
    rows = r.expand_matrix(man)
    order = [x["run_key"] for x in r.execution_order(rows, man["design"]["order_seed"])]
    res = a.audit(head, recs, keys, [x["run_key"] for x in rows], order, m.PINNED_MANIFEST_SHA256)
    res["matrix_sha_header_equal_recomputed"] = head.get("matrix_sha256") == r.matrix_digest(rows)
    js = json.loads((REP / "p5_s3c_main.json").read_text())
    jr = {x["run_key"]: x for x in js["results"]}
    fields = ("status", "objective", "error_class", "validation_status", "wall_seconds", "peak_rss_mb", "peak_vm_mb")
    res["json_report_diffs"] = sum(jr[x["run_key"]].get(f) != x.get(f) for x in recs for f in fields) if set(jr) == set(keys) else -1
    byk = {x["run_key"]: x for x in recs}
    cs = list(csv.DictReader((REP / "p5_s3c_main.csv").open()))
    d = 0
    for c in cs:
        x = byk[c["run_key"]]
        d += sum(str(x[f]) != c[f] for f in ("arm", "solver", "status", "error_class", "validation_status", "budget_kind", "repetition"))
        d += sum(abs(float(c[f]) - x[f]) > 1e-9 for f in ("objective", "wall_seconds", "peak_rss_mb", "peak_vm_mb") if isinstance(x[f], (int, float)))
    res["csv_rows"], res["csv_diffs"] = len(cs), d
    res["md_equals_docs_copy"] = (REP / "p5_s3c_main.md").read_bytes() == (ROOT / "docs/p5/S3C_MAIN_EXPERIMENT.md").read_bytes()
    res["checkpoint_bytes"] = (REP / "p5_s3c_checkpoint.jsonl").stat().st_size
    res["checkpoint_sha256"] = hashlib.sha256((REP / "p5_s3c_checkpoint.jsonl").read_bytes()).hexdigest()
    (REP / "p5_s3d_audit.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k not in ("solver", "paired")}, ensure_ascii=False))
    for p in res["paired"]:
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
