"""K4 senaryo planlarının `/v1/solve` istek gövdelerini deterministik olarak üretir (#372, TASLAK).

`scripts/run_k4_load.py` yük dosyasını ham gövde olarak gönderir; `fixtures/k4/payloads/` ve stres
örnekleri ise yalın problem tanımıdır (protokol §10: "senaryo planları bunları istek gövdesine
(`solver`, `cp_sat.time_limit`) mühürde sarar"). Bu betik her gövdeyi şu biçimde sarar:

    {"cp_sat": {"time_limit": <s>}, "problem": <kaynak JSON>, "solver": "cp_sat"}

`json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=True)` + "\\n". Gövdeler depoya girmez
(12 stres gövdesi ~8 MB tekrar veri olurdu); `payloads/` altına yazılır ve plan dosyalarındaki
`sha256` değerleriyle `--check` doğrular. Yalnız standart kütüphane.

Kullanım (depo kökünden):
    python3 docs/reports/k4/plans/build_bodies.py          # payloads/ altına yazar
    python3 docs/reports/k4/plans/build_bodies.py --check  # bellekte üretir, planlardaki SHA ile karşılaştırır

TASLAK: protokol `DRAFT — NOT SEALED`; SHA-256 değerleri mühürde yeniden hesaplanır (§10).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PLANS_DIR = Path(__file__).resolve().parent
REPO = PLANS_DIR.parents[3]
OUT_DIR = PLANS_DIR / "payloads"
STRESS = "experiments/p1/task_opt_21a/instances/"
FAMILIES = ("S1_BALANCED", "S2_SKILL_SCARCITY", "S3_WORKLOAD_PRESSURE", "S4_MIXED_STRESS")

# gövde adı -> (kaynak problem dosyası, cp_sat.time_limit saniye)
BODIES: dict[str, tuple[str, int]] = {}
for _k in range(1, 6):
    BODIES[f"sched50x5_seed{_k}_tl20"] = (f"fixtures/k4/payloads/K4_SCHED_50x5_SEED_{_k}.json", 20)
    BODIES[f"alloc50x10_seed{_k}_tl20"] = (f"fixtures/k4/payloads/K4_ALLOC_50x10_SEED_{_k}.json", 20)
BODIES["sched120x8_tl20"] = ("fixtures/pilot_uat/pilot_large_feasible_120x8.json", 20)
# S6 `timeout_solve` (#372 sahip kararı 16 Aralık 2026): time_limit 35 > TIMEOUT 30; yalnız S6
# penceresinde QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS drop-in'i ile kabul edilir (protokol §9 adım 5a).
BODIES["sched120x8_tl35"] = ("fixtures/pilot_uat/pilot_large_feasible_120x8.json", 35)
for _fam in FAMILIES:
    for _seed in (20261021, 20261022, 20261023):
        BODIES[f"cra500x100_{_fam.lower()}_{_seed}_tl20"] = (f"{STRESS}PILOT_LARGE_{_fam}_SEED_{_seed}.json", 20)


def body_bytes(name: str) -> bytes:
    src, time_limit = BODIES[name]
    problem = json.loads((REPO / src).read_text(encoding="utf-8"))
    wrapped = {"cp_sat": {"time_limit": time_limit}, "problem": problem, "solver": "cp_sat"}
    return json.dumps(wrapped, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii") + b"\n"


def plan_payloads() -> dict[str, dict]:
    """Plan dosyalarındaki payload girdileri: {plan adı: {anahtar: spec}}."""
    out = {}
    for plan in sorted(PLANS_DIR.glob("S*.json")):
        out[plan.name] = json.loads(plan.read_text(encoding="utf-8")).get("payloads") or {}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="K4 plan gövdelerini üretir veya --check ile doğrular (#372, taslak).")
    ap.add_argument("--check", action="store_true", help="yazmadan üret ve planlardaki SHA-256 ile karşılaştır")
    args = ap.parse_args(argv)
    shas = {name: hashlib.sha256(body_bytes(name)).hexdigest() for name in sorted(BODIES)}
    bad = []
    for plan, payloads in plan_payloads().items():
        for key, spec in sorted(payloads.items()):
            name = Path(spec.get("path", "")).stem
            if spec.get("path") != f"payloads/{name}.json" or name not in shas:
                bad.append(f"{plan}:{key}: tanımsız gövde {spec.get('path')}")
            elif spec.get("sha256") != shas[name]:
                bad.append(f"{plan}:{key}: SHA-256 uyuşmazlığı")
    if not args.check:
        OUT_DIR.mkdir(exist_ok=True)
        for name in sorted(BODIES):
            (OUT_DIR / f"{name}.json").write_bytes(body_bytes(name))
    for name in sorted(BODIES):
        print(f"{shas[name]}  payloads/{name}.json")
    for line in bad:
        print(f"HATA {line}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
