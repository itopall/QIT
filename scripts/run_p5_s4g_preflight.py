#!/usr/bin/env python3
"""P5/S4-g: Ön Kontrol, Düzeltilmiş Süre Yönetimi ve Doğrulama Scripti (Issue #166).

Kullanım:
    python3 scripts/run_p5_s4g_preflight.py [--manifest PATH] [--design PATH] [--checkpoint-dir DIR]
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

DEFAULT_MANIFEST_PATH = Path("reports/p5_s4g_manifest.json")
DEFAULT_DESIGN_PATH = Path("reports/p5_s4g_design.json")
DEFAULT_CHECKPOINT_DIR = Path("reports")
DEFAULT_PREFLIGHT_JSON = Path("reports/p5_s4g_preflight.json")


def main() -> int:
    parser = argparse.ArgumentParser(description="P5/S4-g Ön Kontrol ve Hafif Doğrulama Scripti")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH, help="S4-g manifest JSON yolu")
    parser.add_argument("--design", type=Path, default=DEFAULT_DESIGN_PATH, help="S4-g design JSON yolu")
    parser.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR, help="Checkpoint dizini")
    parser.add_argument("--output-json", type=Path, default=DEFAULT_PREFLIGHT_JSON, help="Çıktı preflight JSON yolu")
    args = parser.parse_args()

    print("================================================================================")
    print(" QIT P5/S4-g — Ön Kontrol, Düzeltilmiş Süre Yönetimi ve Doğrulama")
    print("================================================================================")
    print(f"Manifest:       {args.manifest}")
    print(f"Design:         {args.design}")
    print(f"Checkpoint Dir: {args.checkpoint_dir}")
    print("--------------------------------------------------------------------------------")

    # 1. Manifest ve Design dosyalarının varlığını kontrol et; yoksa üret
    if not args.manifest.exists() or not args.design.exists():
        print("[BİLGİ] Manifest veya Design dosyası bulunamadı, yeniden üretiliyor...")
        ref_manifest = Path("reports/p5_s4c_manifest.json")
        manifest_data = s4g.build_manifest(ref_manifest)
        design_data = s4g.build_design(manifest_data)
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        with open(args.manifest, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=2, ensure_ascii=False)
        with open(args.design, "w", encoding="utf-8") as f:
            json.dump(design_data, f, indent=2, ensure_ascii=False)
        print(f"  [OK] Manifest ve Design üretildi ({len(manifest_data['runs'])} koşu).")

    # 2. 9 Kritik Başlangıç Öncesi Kapı Kontrolü (Preflight Gates)
    print("\n[ADIM 1/2] 9 Kritik Başlangıç Öncesi Kapı Kontrolü (Preflight Gates)...")
    preflight = s4g.run_preflight_checks(args.manifest, args.design, args.checkpoint_dir)

    for gate_name, passed in preflight["gates"].items():
        status_label = "[PASS]" if passed else "[FAIL]"
        print(f"  {status_label:6s} {gate_name}")

    # 3. Deterministik Hafif Smoke Test (3 çözücü x 1 kısa koşu)
    print("\n[ADIM 2/2] Deterministik Hafif Smoke Test (0.5s x 3 Çözücü)...")
    smoke = s4g.run_smoke_test(args.checkpoint_dir)
    print(f"  Smoke Test Durumu: {smoke['status']} (Süre: {smoke['elapsed_seconds']}s, Tüm Çözümler VALID: {smoke['all_valid']})")
    for r in smoke["results"]:
        print(f"    - {r['solver']:22s} | Status: {r['status']:8s} | Val: {r['validation_status']:6s} | Obj: {r['objective']} | ProcWall: {r['proc_wall']:.2f}s | SolveSec: {r['solve_seconds']:.2f}s")

    # Smoke test sonucunu preflight kaydına ekle
    preflight["smoke_test"] = smoke
    if smoke["status"] != "PASS":
        preflight["all_passed"] = False
        preflight["decision"] = "BLOCKED"

    # 4. JSON Raporu Kaydet
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(preflight, f, indent=2, ensure_ascii=False)
    print(f"\n[KAYIT] Preflight makinece okunabilir sonuç: {args.output_json}")

    # 5. Kaynak ve Süre Özeti
    res_est = preflight.get("resource_estimation", {})
    print("--------------------------------------------------------------------------------")
    print(" TAM DENEY TAHMİNİ KAYNAK VE SÜRE GEREKSİNİMİ (828 Koşu):")
    print(f"  Toplam Koşu:       {res_est.get('total_runs', 828)}")
    print(f"  Tahmini Süre:      ~{res_est.get('estimated_proc_wall_hours', 1.5)} saat (~{res_est.get('estimated_proc_wall_minutes', 90)} dakika)")
    print(f"  S4-d Karşılaştırma: {res_est.get('s4d_baseline_proc_wall_hours', 2.42)} saat -> %{res_est.get('estimated_time_savings_pct', 38.6)} süre tasarrufu")
    print(f"  CPU İhtiyacı:      {res_est.get('cpu_requirement')}")
    print(f"  Bellek Sınırı:     {res_est.get('memory_requirement_per_process')}")
    print(f"  Disk Alanı:        {res_est.get('disk_requirement_mb')}")
    print("--------------------------------------------------------------------------------")
    print(f" NİHAİ ÖN KONTROL KARARI: {preflight['decision']}")
    print("================================================================================")

    return 0 if preflight["decision"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
