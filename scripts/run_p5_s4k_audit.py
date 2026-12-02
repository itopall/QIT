#!/usr/bin/env python3
"""QIT P5/S4-k: Bağımsız Süre Koruması Denetim Çalıştırıcısı (Issue #166).

Bu betik:
- PR #186 (HEAD SHA: 2260b4e847ad9f83979a6dfca54806d0c0c5080f) süre koruması mekanizmasını bağımsız denetler.
- conservative_step_guard mekanizmasını sınır durumları, karşı örnekler, telemetri ayrımı ve determinizm açısından test eder.
- Çıktıları reports/p5_s4k_timing_audit.json ve reports/p5_s4k_timing_audit.md olarak kaydeder.
- Nihai bilimsel kararı ve gerekçelerini raporlar; karar FAIL ise 1 çıkış koduyla biter.

Kullanım:
    python3 scripts/run_p5_s4k_audit.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.audit_p5_s4k import audit

JSON_OUT = REPO_ROOT / "reports" / "p5_s4k_timing_audit.json"
MD_OUT = REPO_ROOT / "reports" / "p5_s4k_timing_audit.md"


def main() -> int:
    print("=" * 70)
    print("QIT P5/S4-k: Bağımsız Süre Koruması Denetimi Yürütülüyor...")
    print("=" * 70)

    res = audit()

    # JSON yazımı
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    print(f"✓ JSON raporu kaydedildi: {JSON_OUT}")

    # Markdown özet yazımı
    md_lines = [
        "# P5/S4-k: Bağımsız Süre Koruması Denetim Özeti",
        "",
        f"- **Denetlenen PR:** #{res['pr_audited']} (`task/p5-s4j-timing-guard`)",
        f"- **HEAD SHA:** `{res['head_sha_audited']}`",
        f"- **Taban SHA (main):** `{res['base_sha_audited']}`",
        f"- **Nihai Karar:** **`{res['final_verdict']}`**",
        *[f"  - {reason}" for reason in res.get("verdict_reasons", [])],
        f"- **Denetim Süresi:** {res['audit_wall_seconds']:.3f} saniye",
        "",
        "## Alt Kararlar",
        "",
        "| Kontrol Alanı | Karar |",
        "|---|---|",
        f"| PR #186 Artefakt Bütünlüğü | `{res['verdicts']['artifacts_integrity']}` |",
        f"| Sınır Durumları ve safety_margin / initial_step_estimate | `{res['verdicts']['edge_cases_and_boundaries']}` |",
        f"| Karşı Örneklerin Yeniden Üretilmesi | `{res['verdicts']['counter_examples_reproduced']}` |",
        f"| Deterministik QAOA Korumalı/Korumasız Kıyas | `{res['verdicts']['deterministic_qaoa_guard_comparison']}` |",
        f"| Telemetri Ayrımı (proc_wall, solve_sec, overhead) | `{res['verdicts']['telemetry_and_solver_separation']}` |",
        f"| Seed Determinizmi ve Fallback Çözüm Geçerliliği | `{res['verdicts']['seed_determinism_and_fallback']}` |",
        "",
        "## Süre Aşımı ve Çözüm Geçerliliği Özeti",
        "",
        f"- **PR #186 Korumasız Maksimum Aşım:** `+{res['max_observed_overshoot_in_pr186_unguarded']:.4f}s`",
        f"- **PR #186 Korumalı Maksimum Aşım:** `+{res['max_observed_overshoot_in_pr186_guarded']:.4f}s`",
        f"- **Çözüm Geçerlilik Oranı:** %{res['solution_validity_rate'] * 100:.1f} (`VALID`)",
        "",
        "## Bilimsel Uyarılar (Warnings)",
        "",
    ]

    for w in res["warnings"]:
        md_lines.extend([
            f"### [{w['id']}] {w['title']}",
            f"- **Bulgu:** {w['finding']}",
            f"- **Öneri:** {w['recommendation']}",
            "",
        ])

    with open(MD_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"✓ Markdown raporu kaydedildi: {MD_OUT}")

    print("\nDenetim Sonuçları:")
    for k, v in res["verdicts"].items():
        print(f"  - {k}: {v}")
    print(f"\nNihai Bilimsel Karar: {res['final_verdict']}")
    for reason in res.get("verdict_reasons", []):
        print(f"  - {reason}")
    print(f"Uyarı Sayısı: {len(res['warnings'])}")
    print("=" * 70)

    return 1 if res["final_verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
