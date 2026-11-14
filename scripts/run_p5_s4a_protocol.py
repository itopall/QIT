#!/usr/bin/env python3
"""P5/S4-a: protokol tasarımı + ≤2 dk preflight (512 MiB RLIMIT_AS). TAM DENEY ÇALIŞTIRILMAZ.

Kullanım: python3 scripts/run_p5_s4a_protocol.py [--out-dir reports]
Çıktı: reports/p5_s4a_design.json, reports/p5_s4a_feasibility.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qit_solver import p5_s4a_protocol as p  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(ROOT / "reports"))
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    design = p.build_design()
    pre = p.run_preflight()
    verdict = p.decide(pre=pre, design=design)
    (out / "p5_s4a_design.json").write_text(json.dumps(design, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    (out / "p5_s4a_feasibility.json").write_text(
        json.dumps({"preflight": pre, "verdict": verdict}, indent=2, ensure_ascii=False, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"decision": verdict["decision"], "blockers": verdict["blockers"], "elapsed": round(pre["elapsed_seconds"], 1),
                      "vmpeak_max_mib": pre["vmpeak_max_mib"], "estimate_h": verdict["estimate"]["total_upper_bound_hours"]}, ensure_ascii=False))
    return 0 if verdict["decision"] == "READY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
