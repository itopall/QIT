#!/usr/bin/env python3
"""P5/S4-m: Bağımsız Son Denetim Çalıştırıcı Betiği (Issue #166)."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.audit_p5_s4m import run_full_audit

if __name__ == "__main__":
    res = run_full_audit()
    verdict = res.get("verdict")
    if verdict in ("PASS", "PASS_WITH_WARNINGS"):
        print(f"\n[OK] P5/S4-m Denetimi Başarıyla Tamamlandı: {verdict}")
        sys.exit(0)
    else:
        print(f"\n[FAIL] P5/S4-m Denetimi Başarısız Oldu: {verdict}")
        sys.exit(1)
