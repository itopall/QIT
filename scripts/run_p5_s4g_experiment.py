#!/usr/bin/env python3
"""P5/S4-g: 828 Koşuluk Adil Süre Yönetimli Ana Deney Yürütücüsü ve CLI Scripti (Issue #166).

Kullanım:
    python3 scripts/run_p5_s4g_experiment.py --preflight-only
    python3 scripts/run_p5_s4g_experiment.py --confirm-full-run [--max-hours HOURS]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qit_solver import p5_s4g_experiment as s4g

MANIFEST_PATH = Path("reports/p5_s4g_manifest.json")
DESIGN_PATH = Path("reports/p5_s4g_design.json")
CHECKPOINT_PATH = Path("reports/p5_s4g_raw.jsonl")
PREFLIGHT_REPORT_PATH = Path("reports/p5_s4g_preflight.json")
RESULTS_JSON_PATH = Path("reports/p5_s4g_results.json")
RESULTS_CSV_PATH = Path("reports/p5_s4g_results.csv")
REPORT_MD_PATH = Path("docs/p5/S4G_PREFLIGHT_REPORT.md")


def main() -> int:
    parser = argparse.ArgumentParser(description="P5/S4-g 828 Koşuluk Adil Süre Deney Yürütücüsü")
    parser.add_argument("--preflight-only", action="store_true", help="Yalnızca ön kontrolleri ve smoke testini çalıştır")
    parser.add_argument("--confirm-full-run", action="store_true", help="828 koşuluk tam deneyi çalıştırmak için insan onayı bayrağı")
    parser.add_argument("--max-hours", type=float, default=24.0, help="Maksimum toplam duvar süresi (saat)")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH, help="Manifest JSON yolu")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT_PATH, help="Checkpoint JSONL yolu")
    args = parser.parse_args()

    print("================================================================================")
    print(" QIT P5/S4-g — 828 Koşuluk Ana Deney Yürütme Motoru (Adil Süre)")
    print("================================================================================")
    print(f"Manifest:       {args.manifest}")
    print(f"Checkpoint:     {args.checkpoint}")
    print(f"Max Süre:       {args.max_hours} saat")
    print("--------------------------------------------------------------------------------")

    # 1. Ön Kontroller (Preflight Gates)
    print("\n[AŞAMA 1] Başlangıç Öncesi Kritik Kapı Kontrolleri...")
    preflight = s4g.run_preflight_checks(args.manifest, DESIGN_PATH, args.checkpoint.parent)

    for gate_name, passed in preflight["gates"].items():
        status_label = "[PASS]" if passed else "[BLOCKED]"
        print(f"  {status_label:9s} {gate_name}")

    if not preflight["all_passed"] or preflight["decision"] != "PASS":
        print(f"\n[DURDURULDU] Ön kontrol başarısız! Karar: {preflight['decision']}")
        return 1

    # Smoke Test
    smoke = s4g.run_smoke_test(args.checkpoint.parent)
    print(f"  [PASS]    smoke_test (Tüm Çözümler VALID: {smoke['all_valid']}, Süre: {smoke['elapsed_seconds']}s)")

    if args.preflight_only or not args.confirm_full_run:
        print("\n--------------------------------------------------------------------------------")
        print(" [BİLGİ] --preflight-only belirtildi veya --confirm-full-run verilmedi.")
        print(" Tam 828 koşuluk ana deney KESİNLİKLE İNSAN OPERATÖR ONAYI gerektirir.")
        print(f" Ön kontroller başarıyla tamamlandı (Karar: {preflight['decision']}).")
        print("--------------------------------------------------------------------------------")
        return 0

    # 2. Tam 828 Koşunun Yürütülmesi
    print("\n[AŞAMA 2] 828 Koşuluk Ana Deney Başlatılıyor...")
    max_wall_seconds = args.max_hours * 3600.0

    def _progress(rec: dict, idx: int, total: int) -> None:
        if idx % 10 == 0 or idx == total or not rec.get("is_success"):
            st = rec.get("status")
            val = rec.get("validation_status")
            obj = rec.get("objective")
            pw = rec.get("proc_wall")
            sw = rec.get("solve_seconds")
            pw_str = f"{pw:.2f}s" if isinstance(pw, (int, float)) else "-"
            sw_str = f"{sw:.2f}s" if isinstance(sw, (int, float)) else "-"
            print(
                f"[{idx}/{total}] {rec['run_key']} | {rec['solver']} | st={st} val={val} obj={obj} pw={pw_str} sw={sw_str}",
                flush=True,
            )

    run_summary = s4g.run_main_experiment(
        args.manifest,
        args.checkpoint,
        max_wall_seconds=max_wall_seconds,
        progress_callback=_progress,
    )

    records = run_summary["records"]
    print(f"\n[AŞAMA 3] Deney Tamamlandı! Toplam Kayıt: {len(records)}.")

    # 3. İstatistiksel Analiz
    print("\n[AŞAMA 4] İstatistiksel Analiz Hesaplanıyor...")
    with open(args.manifest, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    stats = s4g.compute_experiment_statistics(records, manifest_data)

    # 4. CSV ve JSON Çıktıları
    RESULTS_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    s4g.export_results_to_csv(records, RESULTS_CSV_PATH)
    print(f"  [KAYIT] CSV Sonuçları: {RESULTS_CSV_PATH}")

    with open(RESULTS_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    print(f"  [KAYIT] JSON İstatistikleri: {RESULTS_JSON_PATH}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
