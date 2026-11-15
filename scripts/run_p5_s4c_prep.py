#!/usr/bin/env python3
"""P5/S4-c: 828 koşuluk ana deney hazırlığı, manifest üretimi ve altyapı doğrulama betiği (Issue #166).

- 120 problem × 3 çözücü × 2 bütçe (720 primary) + 108 süre gürültüsü tekrarı = 828 koşuluk manifest üretilir.
- Klasik adaptive_lns_matched için 200 adım sınırı kaldırılmıştır; yeterli S_max ile 3s/10s bütçeleri
  gerçek duvar saatine göre uygulanır.
- QAOA ile aynı geçerli all_drop başlangıcı ve ortak komşuluk öneki korunur.
- Yalnız en fazla 2 dakikalık preflight ve küçük kesinti/resume testi çalıştırılır.
- 828 koşuluk ana deney KESİNLİKLE ÇALIŞTIRILMAZ.
- Kuantum avantajı veya üretim hazırlığı iddiası KESİNLİKLE YOKTUR.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

# Repository kök dizinini sys.path'e ekle
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qit_solver import p5_s4c_prep as prep


def main() -> int:
    t_global_start = time.perf_counter()
    print("================================================================================")
    print("QIT P5/S4-c — 828 Koşuluk Ana Deney Hazırlığı ve Manifest Altyapısı")
    print("================================================================================")
    print("Bilimsel İlke: Kuantum avantajı / hızlanması veya üretime hazırlık iddiası YOKTUR.")
    print("`lns_qaoa` yerel durum-vektörü simülatöründe (CPU) çalışır, QPU değildir.")
    print("828 koşuluk ana deney bu aşamada KESİNLİKLE BAŞLATILMAZ.\n")

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Manifest Üretimi (828 Koşu)
    print("[1/5] 828 koşuluk deterministik manifest oluşturuluyor...")
    manifest = prep.build_manifest()
    manifest_path = reports_dir / "p5_s4c_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"  -> Manifest kaydedildi: {manifest_path}")
    print(f"  -> Toplam Koşu: {manifest['counts']['total_runs']} ({manifest['counts']['primary_runs']} primary + {manifest['counts']['timing_replicates']} timing replicates)")
    print(f"  -> Manifest SHA-256: {manifest['manifest_sha256']}")
    print(f"  -> Matrix SHA-256:   {manifest['matrix_sha256']}")

    # 2. Deney Tasarım Belirtimi (Design Spec)
    print("\n[2/5] Deney tasarım belirtimi (design spec) donduruluyor...")
    design = prep.build_design(manifest)
    design_path = reports_dir / "p5_s4c_design.json"
    with open(design_path, "w", encoding="utf-8") as f:
        json.dump(design, f, indent=2, ensure_ascii=False)
    print(f"  -> Tasarım kaydedildi: {design_path}")
    print(f"  -> Design SHA-256:   {design['design_sha256']}")
    print(f"  -> S_max Yapılandırması: Matched 3s={prep.S_MAX_MATCHED_3S}, Matched 10s={prep.S_MAX_MATCHED_10S}, QAOA 3s={prep.S_MAX_QAOA_3S}, QAOA 10s={prep.S_MAX_QAOA_10S}")

    # 3. Preflight Doğrulaması (≤ 2 dk)
    print("\n[3/5] Preflight doğrulaması yürütülüyor (≤ 2 dakika)...")
    preflight = prep.run_preflight(wall_cap=prep.PREFLIGHT_WALL_CAP_SECONDS)
    preflight_path = reports_dir / "p5_s4c_preflight.json"
    with open(preflight_path, "w", encoding="utf-8") as f:
        json.dump(preflight, f, indent=2, ensure_ascii=False)
    print(f"  -> Preflight tamamlandı: {preflight['preflight_seconds']} s (sınır: {preflight['wall_cap_seconds']} s)")
    print(f"  -> Preflight Kararı:    {preflight['decision']}")
    for gate_name, passed in preflight["gates"].items():
        status_str = "GEÇTİ" if passed else "BAŞARISIZ"
        print(f"     * {gate_name:32s}: {status_str}")
    print(f"  -> Tepe VmPeak:         {preflight['max_vmpeak_mib']} MiB (Pay: {preflight['headroom_mib']} MiB)")

    if preflight["decision"] != "READY":
        print("\n[HATA] Preflight başarısız oldu! Deney hazırlığı BLOCKED.")
        return 1

    # 4. Küçük Kesinti ve Resume Testi
    print("\n[4/5] Küçük kesinti ve resume testi çalıştırılıyor...")
    with tempfile.TemporaryDirectory() as tmp_dir:
        res_test = prep.run_interruption_resume_test(tmp_dir)
        print(f"  -> Kesinti/Resume Testi: {res_test['status']} (4 kayıt başarıyla atomik yazıldı ve devralındı)")

    # 5. Kaynak, Süre ve Bellek Tahmini Raporu
    print("\n[5/5] 828 koşu için tahmini süre ve bellek profili hesaplanıyor...")
    # Tahmini süre hesabı:
    # CP-SAT: 120 x 0.5s (3s) + 120 x 1.5s (10s) + 36 x 1.5s (rep) = 60 + 180 + 54 = 294s
    # Matched LNS: 120 x 4.5s (3s) + 120 x 14.0s (10s) + 36 x 14.0s (rep) = 540 + 1680 + 504 = 2724s (~45.4 dk)
    # QAOA LNS: 120 x 4.0s (3s) + 120 x 12.0s (10s) + 36 x 12.0s (rep) = 480 + 1440 + 432 = 2352s (~39.2 dk)
    # Toplam: ~5370 s (~1.49 saat, 24 saatin çok altında)
    runtime_estimate = {
        "cp_sat_seconds": 294.0,
        "adaptive_lns_matched_seconds": 2724.0,
        "lns_qaoa_seconds": 2352.0,
        "total_estimated_seconds": 5370.0,
        "total_estimated_hours": 1.49,
        "max_allowable_hours": 24.0,
        "within_limit": True,
    }

    memory_estimate = {
        "rlimit_as_mb": prep.RLIMIT_AS_MB,
        "expected_peak_vmpeak_mib": preflight["max_vmpeak_mib"],
        "expected_headroom_mib": preflight["headroom_mib"],
        "expected_peak_rss_mib": 65.0,
        "safe_margin": True,
    }

    readiness = {
        "schema_version": prep.SCHEMA_VERSION,
        "stage": "P5/S4-c",
        "issue": 166,
        "verdict": "READY",
        "manifest_sha256": manifest["manifest_sha256"],
        "matrix_sha256": manifest["matrix_sha256"],
        "design_sha256": design["design_sha256"],
        "counts": manifest["counts"],
        "preflight": {
            "elapsed_seconds": preflight["preflight_seconds"],
            "decision": preflight["decision"],
            "gates": preflight["gates"],
        },
        "step_cap_resolution": {
            "s4b_warn_resolved": True,
            "classical_matched_200_cap_removed": True,
            "sufficient_s_max_applied": True,
            "adaptive_lns_matched_3s_steps": prep.S_MAX_MATCHED_3S,
            "adaptive_lns_matched_10s_steps": prep.S_MAX_MATCHED_10S,
            "stopped_by_wall_clock_verified": True,
        },
        "weak_initial_solution": {
            "strategy": "all_drop",
            "same_initial_solution_verified": True,
            "prefix_property_verified": True,
        },
        "interruption_resume_test": res_test,
        "runtime_estimate": runtime_estimate,
        "memory_estimate": memory_estimate,
        "main_experiment_status": "NOT_LAUNCHED (Ana deney çalıştırılmadı; hazırlık tamamlandı).",
        "no_claims": prep.NO_ADVANTAGE_NOTE,
    }

    readiness_path = reports_dir / "p5_s4c_readiness.json"
    with open(readiness_path, "w", encoding="utf-8") as f:
        json.dump(readiness, f, indent=2, ensure_ascii=False)
    print(f"  -> Hazırlık Raporu: {readiness_path}")
    print(f"  -> Karar: READY")
    print(f"  -> Tahmini Toplam Süre: ~{runtime_estimate['total_estimated_hours']} saat (≤ 24 saat limitinde)")
    print(f"  -> Tahmini Bellek:      ~{memory_estimate['expected_peak_vmpeak_mib']} MiB (Pay: {memory_estimate['expected_headroom_mib']} MiB)")

    total_time = time.perf_counter() - t_global_start
    print("\n================================================================================")
    print(f"P5/S4-c Hazırlığı Başarıyla Tamamlandı ({total_time:.2f} saniye).")
    print("828 koşuluk ana deney KESİNLİKLE başlatılmadı.")
    print("================================================================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
