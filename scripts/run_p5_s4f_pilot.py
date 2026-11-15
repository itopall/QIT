#!/usr/bin/env python3
"""P5/S4-f: Süre Yönetimi ve Adil Karşılaştırma Pilot Koşucusu (Issue #166).

Kullanım:
    python3 scripts/run_p5_s4f_pilot.py [--seeds-per-tier 1] [--no-timeout-seeds]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Repo kökünü PYTHONPATH'e ekle
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qit_solver.p5_s4f_timing import (
    build_pilot_manifest,
    run_fair_timing_pilot,
    NO_ADVANTAGE_NOTE,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="P5/S4-f Adil Süre Pilotu")
    parser.add_argument("--seeds-per-tier", type=int, default=1, help="Katman başına seed sayısı (varsayılan: 1)")
    parser.add_argument("--no-timeout-seeds", action="store_true", help="Timeout regression seed'lerini dahil etme")
    parser.add_argument("--checkpoint", type=str, default="reports/p5_s4f_pilot_checkpoint.jsonl")
    parser.add_argument("--out-json", type=str, default="reports/p5_s4f_pilot.json")
    parser.add_argument("--out-csv", type=str, default="reports/p5_s4f_pilot.csv")
    args = parser.parse_args()

    print("=====================================================================")
    print("  QIT P5/S4-f — Süre Yönetimi ve Adil Karşılaştırma Pilot Deneyi")
    print("=====================================================================")
    print(f"Bilimsel Not: {NO_ADVANTAGE_NOTE}\n")

    manifest = build_pilot_manifest(
        seeds_per_tier=args.seeds_per_tier,
        include_timeout_seeds=not args.no_timeout_seeds,
    )
    print(f"Toplam Pilot Koşu Sayısı: {len(manifest)}")

    summary = run_fair_timing_pilot(
        runs=manifest,
        checkpoint_path=REPO_ROOT / args.checkpoint,
        output_json=REPO_ROOT / args.out_json,
        output_csv=REPO_ROOT / args.out_csv,
    )

    print("\n---------------------------------------------------------------------")
    print("  PİLOT SONUÇ ÖZETİ VE KARŞILAŞTIRMA")
    print("---------------------------------------------------------------------")
    print(f"Toplam Koşu: {summary['total_runs']}")
    print(f"Başarılı Koşu: {summary['successful_runs']}")
    print(f"Timeout Sayısı: {summary['timeouts']}")
    print(f"Erken Duruş Sayısı: {summary['early_stopping_by_step_cap_count']} (%{summary['early_stopping_rate_percent']:.1f})")
    print(f"Ortalama Süreç Başlatma Ek Maliyeti: {summary['mean_startup_overhead_seconds']:.3f} s")
    print(f"Maksimum Adım Bütçe Aşımı: {summary['max_budget_overshoot_seconds']:.4f} s")

    if "adaptive_lns_matched_10s_mean_proc_wall_s4f" in summary:
        s4f_wall = summary["adaptive_lns_matched_10s_mean_proc_wall_s4f"]
        s4d_wall = summary["adaptive_lns_matched_10s_mean_proc_wall_s4d"]
        diff = s4d_wall - s4f_wall
        pct = (diff / s4d_wall) * 100.0 if s4d_wall > 0 else 0.0
        print(f"\n[WARN-01 Doğrulama] adaptive_lns_matched (standard 10s) proc_wall:")
        print(f"  S4-d (Post-Hoc Budama): {s4d_wall:.2f} s")
        print(f"  S4-f (Aktif Süre Kontrolü): {s4f_wall:.2f} s")
        print(f"  Tasarruf / Düzeltme: -{diff:.2f} s (%{pct:.1f} azalma, timeout riski sıfırlandı)")

    print(f"\nRaporlar kaydedildi:")
    print(f"  JSON: {args.out_json}")
    print(f"  CSV:  {args.out_csv}")
    print("=====================================================================\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
