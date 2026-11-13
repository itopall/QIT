#!/usr/bin/env python3
"""P5/S3-b: 720 koşuluk ana deney hazırlık denetimi + ≤2 dk preflight (ana deney ÇALIŞTIRILMAZ).

Kullanım: python3 scripts/run_p5_s3b_readiness.py [--out-dir reports] [--wall-cap 100]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qit_solver import p5_s3b_readiness as r  # noqa: E402
from qit_solver import p5_s2e_design as d  # noqa: E402

MANIFEST = ROOT / "reports" / "p5_s2e_experiment_manifest.json"
PILOT = ROOT / "reports" / "p5_s3a_pilot.json"
CORE = (d.SOLVER_CP_SAT, d.SOLVER_HEURISTIC, d.SOLVER_LNS, d.SOLVER_LNS_QAOA)


def probe_rows(rows):
    """Gerçek 720'lik matristen küçük alt küme: ağır katman (xl/large/core_high) × çözücüler + küçük kuantum kolu; tekrar 1, seed 42."""
    pick = []
    for tier in ("xl_med", "large_high", "core_high"):
        for sv in CORE:
            pick += [x for x in rows if x["arm"] == "A_core" and x["tier"] == tier and x["seed"] == 42 and x["solver"] == sv and x["repetition"] == 1]
    for tier in ("xl_med", "large_high"):
        pick += [x for x in rows if x["arm"] == "A2_matched_lns" and x["tier"] == tier and x["seed"] == 42
                 and x["solver"] == d.SOLVER_LNS_MATCHED and x["repetition"] == 1]
    pick += [x for x in rows if x["arm"] == "B_quantum_small" and x["tier"] == "small_low" and x["seed"] == 42
             and x["solver"] in (d.SOLVER_QUANTUM_LOCAL, d.SOLVER_CP_SAT) and x["repetition"] == 1]
    pick += [x for x in rows if x["instance_id"] == "ra_s2e_small_high_s8020" and x["repetition"] == 1]   # yeni seed: 3 çözücü
    return pick


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(ROOT / "reports"))
    ap.add_argument("--wall-cap", type=float, default=100.0)
    a = ap.parse_args()
    t0 = time.perf_counter()
    manifest = r.load_manifest(MANIFEST)
    rows = r.expand_matrix(manifest)
    audit = r.audit_matrix(manifest, rows)
    support = r.audit_support(rows)
    order_seed = manifest["design"]["order_seed"]
    msha, xsha = manifest["manifest_sha256"], r.matrix_digest(rows)

    # Bilgilendirici: üretilemeyen örnekler dışlanırsa matris
    alt_rows = r.expand_matrix(manifest, exclude_instances=support["ungeneratable_instances"])
    alt_audit = r.audit_matrix(manifest, alt_rows, expected_runs=len(alt_rows))

    # ≤2 dk preflight: gerçek matristen alt küme, checkpoint kesinti/devam/tekrar testi ile
    sub = probe_rows(rows)
    probe_records, probe_errors, resume = [], [], {}
    with tempfile.TemporaryDirectory(prefix="p5s3b_") as tmp:
        ck = Path(tmp) / "ckpt.jsonl"
        mk = lambda: r.CheckpointStore(ck, msha, xsha)  # noqa: E731
        # 1. oturum: kesinti simülasyonu (6 koşu)
        with mk() as s1:
            rep1 = r.run_resumable(sub, s1, order_seed, max_runs=6)
        # 2. oturum: devam (kalan, wall-cap'e kadar)
        with mk() as s2:
            before = len(s2.records)
            rep2 = r.run_resumable(sub, s2, order_seed, wall_cap_seconds=a.wall_cap - (time.perf_counter() - t0))
        # 3. oturum: tekrar çalıştırma (hiçbir şey yeniden koşmamalı)
        with mk() as s3:
            n3 = len(s3.records)
            rep3 = r.run_resumable(sub, s3, order_seed, max_runs=0 if rep2["remaining"] else None)
            dup_added = s3.add(next(iter(s3.records)), {"x": 1})
            probe_records = list(s3.records.values())
            verify = s3.verify_against(sub)
        resume = {"session1": rep1, "session2": rep2, "session3": rep3, "records_after_s1": before, "records_after_s2": n3,
                  "duplicate_add_accepted": dup_added, "verify": verify,
                  "ok": rep1["executed"] == 6 and before == 6 and rep2["remaining"] == 0 and rep3["executed"] == 0
                        and not dup_added and verify["ok"] and verify["pending"] == 0 and n3 == len(sub)}
    expected_solver_outcomes = []
    for x in probe_records:
        if x["solver"] == "quantum_local" and x.get("error_class") == "SOLVER_ERROR" and x.get("error_message") == "NO_FEASIBLE_SAMPLE":
            # Meşru çözücü sonucu (altyapı hatası değil): onarımsız tek atış 1024 shot'ta uygun örnek bulamadı; başarı oranına
            # BAŞARISIZ olarak girer. Seed seçimi çözücü sonucuna göre yapılmadı (sabit sıra); risk olarak raporlanır.
            expected_solver_outcomes.append(f"{x['run_key']}: NO_FEASIBLE_SAMPLE")
        elif x.get("error_class") not in ("NONE", None) or x["status"] not in ("OPTIMAL", "FEASIBLE"):
            probe_errors.append(f"{x['run_key']}: {x['status']}/{x.get('error_class')}")
    pilot = json.loads(PILOT.read_text())["results"]
    est = r.estimate_resources(rows, pilot, probe_records)
    ok_rl, rl_msg = r.rlimit_probe()
    verdict = r.decide(manifest_ok=True, matrix_audit=audit, support=support, estimate=est, rlimit_ok=ok_rl,
                       resume_ok=resume["ok"], probe_errors=probe_errors)
    out = {"schema_version": r.SCHEMA_VERSION, "issue": 166, "stage": "P5/S3-b", "decision": verdict["decision"],
           "blockers": verdict["blockers"], "manifest_sha256": msha, "matrix_sha256": xsha, "planned_runs": len(rows),
           "matrix_audit": audit, "support_audit": support, "excluded_alternative": {
               "excluded_instances": sorted(support["ungeneratable_instances"]), "runs": len(alt_rows), "audit_ok": alt_audit["ok"],
               "audit_problems": alt_audit["problems"], "by_arm": alt_audit["by_arm"], "by_tier": alt_audit["by_tier"]},
           "rlimit_probe": {"ok": ok_rl, "detail": rl_msg}, "preflight": {"probe_runs": len(sub), "probe_wall_seconds": round(time.perf_counter() - t0, 1),
           "resume_test": resume, "probe_errors": probe_errors, "expected_solver_outcomes": expected_solver_outcomes, "probe_status": dict(Counter(x["status"] for x in probe_records))},
           "estimate": est, "probe_records": probe_records,
           "limits": {"workers": 1, "threads": 1, "rlimit_as_mb": r.RLIMIT_AS_MB, "timeout_default": 30, "timeout_max": 120}}
    od = Path(a.out_dir)
    (od / "p5_s3b_readiness.json").write_text(json.dumps(out, indent=2, ensure_ascii=False, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(f"decision={verdict['decision']} blockers={len(verdict['blockers'])} probe_wall={out['preflight']['probe_wall_seconds']}s resume_ok={resume['ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
