#!/usr/bin/env python3
"""P5/S4-b: Zayıf ortak başlangıç çözümü, LNS izleme, cost_at_wall ve pilot doğrulama (Issue #166).

Kullanım: python3 scripts/run_p5_s4b_pilot.py [--out-dir reports]
Çıktılar:
  reports/p5_s4b_design.json
  reports/p5_s4b_preflight.json
  reports/p5_s4b_pilot.json
  reports/p5_s4b_checkpoint.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qit_solver import p5_s4b_pilot as p  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(ROOT / "reports"))
    ap.add_argument("--seeds-per-tier", type=int, default=p.PILOT_SEEDS_PER_TIER)
    ap.add_argument("--preflight-cap", type=float, default=p.PREFLIGHT_WALL_CAP_SECONDS)
    ap.add_argument("--pilot-cap", type=float, default=p.PILOT_WALL_CAP_SECONDS)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_file = out_dir / "p5_s4b_checkpoint.jsonl"

    print(">>> 1. S4-b Pilot Tasarım Belirtimi oluşturuluyor...")
    design = p.build_pilot_design(seeds_per_tier=args.seeds_per_tier)
    (out_dir / "p5_s4b_design.json").write_text(
        json.dumps(design, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"    Tasarım SHA-256: {design['design_sha256']}")

    print(">>> 2. S4-b Kaynak ve Başlangıç Zayıflatma Preflight'ı (≤ 2 dk) çalıştırılıyor...")
    preflight = p.run_preflight(wall_cap=args.preflight_cap)
    (out_dir / "p5_s4b_preflight.json").write_text(
        json.dumps(preflight, indent=2, ensure_ascii=False, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    print(f"    Preflight süre: {preflight['elapsed_seconds']:.1f}s / {preflight['wall_cap_seconds']:.1f}s (geçti: {preflight['within_cap']})")
    print(f"    RLIMIT_AS 512 MiB uygulandı: {preflight['rlimit_verified_all_probes']}")
    print(f"    İki LNS kolu da iyileştirme yaptı: {preflight['both_lns_improved_all_tiers']}")
    print(f"    Aynı başlangıç çözümü: {preflight['same_initial_solution_all_tiers']}")

    print(">>> 3. S4-b Sınırlı Pilot (≤ 5 dk, 6 örnek) çalıştırılıyor...")
    pilot = p.run_pilot(
        checkpoint_path=checkpoint_file,
        seeds_per_tier=args.seeds_per_tier,
        wall_cap=args.pilot_cap,
    )
    (out_dir / "p5_s4b_pilot.json").write_text(
        json.dumps(pilot, indent=2, ensure_ascii=False, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    print(f"    Pilot süre: {pilot['elapsed_seconds']:.1f}s / {pilot['wall_cap_seconds']:.1f}s (geçti: {pilot['within_cap']})")
    print(f"    Değerlendirilen örnek sayısı: {pilot['instances_evaluated']}")

    print(">>> 4. Pilot Karar Kapısı Değerlendiriliyor...")
    verdict = p.decide_pilot(preflight=preflight, pilot=pilot, design=design)
    (out_dir / "p5_s4b_verdict.json").write_text(
        json.dumps(verdict, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    print(">>> 5. Teknik Denetim (Audit) Kararı Üretiliyor (PASS/WARN/BLOCKED)...")
    audit_res = p.audit_pilot(preflight=preflight, pilot=pilot, design=design)
    (out_dir / "p5_s4b_audit.json").write_text(
        json.dumps(audit_res, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "verdict": audit_res["verdict"],
        "decision": verdict["decision"],
        "warnings": audit_res["warnings"],
        "blockers": verdict["blockers"],
        "preflight_elapsed": round(preflight["elapsed_seconds"], 1),
        "pilot_elapsed": round(pilot["elapsed_seconds"], 1),
        "vmpeak_max_mib": pilot["memory"]["vmpeak_max_mib"],
        "matched_median_improvement": round(pilot["cost_improvements"][p.SOLVER_LNS_MATCHED]["median"], 4),
        "qaoa_median_improvement": round(pilot["cost_improvements"][p.SOLVER_LNS_QAOA]["median"], 4),
    }, ensure_ascii=False, indent=2))

    return 0 if verdict["decision"] == "READY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
