"""K4 (#372) temsilî yük üreteci (qit-k4-payload-v1): deterministik, yalnız standart kütüphane.

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md §0 D3 ve §10 (DRAFT — NOT SEALED).
Üretilenler problem dosyalarıdır (stres kolundaki `fixtures/pilot_uat/...` ve `PILOT_LARGE_*` ile aynı
düzeyde); senaryo planları bunları istek gövdesine sarar. Örnek sayısı, tohum listesi ve çekiliş sırası bu
dosyanın parçasıdır: herhangi birini değiştirmek her çıktıyı değiştirir. Çıktıların SHA-256 değerleri
mühür PR'ında §10'a yazılır; bu betiğin varlığı protokolü mühürlemez.

Yalnız sentetik veri (D8): burada üretilen hiçbir şey gerçek bir işletme hakkında iddia taşımaz.

Kullanım:
    python3 scripts/gen_k4_payloads.py --out fixtures/k4/payloads   # yaz
    python3 scripts/gen_k4_payloads.py --check fixtures/k4/payloads # yeniden üret, bayt bayt karşılaştır
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

GENERATOR_VERSION = "qit-k4-payload-v1"

# D3: tipik boyutlar.
SCHED_JOBS = 50
SCHED_MACHINES = 5
ALLOC_TASKS = 50
ALLOC_RESOURCES = 10

# Ön kayıtlı örnek sayısı ve tohumlar (her tip için 5 örnek).
SEEDS: Tuple[int, ...] = (1, 2, 3, 4, 5)

# Çizelgeleme parametreleri (#380 qit-380-synth-v1 çekiliş düzeninden uyarlandı; kurulum süresi yok,
# çünkü içe aktarma şablonu kurulum alanı taşımaz).
SCHED_TIGHTNESS = 0.4
SCHED_DUE_DATE_RANGE = 0.4
SCHED_ELIGIBILITY_PROBABILITY = 0.8

# Atama parametreleri (TASK_OPT_21A s1_balanced düzeninden 50 × 10'a uyarlandı).
SKILL_VOCABULARY: Tuple[str, ...] = (
    "backend", "frontend", "devops", "security", "database",
    "data_engineering", "cloud_arch", "ml_ops", "qa_automation", "mobile",
)
ALLOC_CAPACITY = 8
ALLOC_MIN_WORKLOAD = 2
ALLOC_MAX_WORKLOAD = 28
ALLOC_DROP_COST = 500.0

SCHED_PREFIX = "K4_SCHED_50x5"
ALLOC_PREFIX = "K4_ALLOC_50x10"


def instance_seed(kind: str, seed: int) -> int:
    text = f"{GENERATOR_VERSION}|{kind}|seed={seed}"
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


def generate_scheduling(seed: int) -> Dict[str, Any]:
    """`qit_solver.scheduling.parse_scheduling_dict` biçiminde 50 iş × 5 makine problemi."""
    rng = random.Random(instance_seed("scheduling", seed))
    jobs = [f"J{i:03d}" for i in range(1, SCHED_JOBS + 1)]
    machines = [f"M{i}" for i in range(1, SCHED_MACHINES + 1)]

    speed = {m: rng.uniform(0.8, 1.2) for m in machines}
    processing: Dict[str, Dict[str, int]] = {}
    for j in jobs:
        base = rng.randint(5, 50)
        processing[j] = {m: max(1, round(base * speed[m] * rng.uniform(0.9, 1.1))) for m in machines}

    eligibility: Dict[str, List[str]] = {}
    for j in jobs:
        eligible = [m for m in machines if rng.random() < SCHED_ELIGIBILITY_PROBABILITY]
        if not eligible:
            eligible = [rng.choice(machines)]
        eligibility[j] = eligible

    def mean_eligible(j: str) -> float:
        return sum(processing[j][m] for m in eligibility[j]) / len(eligibility[j])

    load = sum(mean_eligible(j) for j in jobs) / len(machines)
    low = load * (1.0 - SCHED_TIGHTNESS - SCHED_DUE_DATE_RANGE / 2.0)
    high = load * (1.0 - SCHED_TIGHTNESS + SCHED_DUE_DATE_RANGE / 2.0)
    due_dates = {
        j: max(min(processing[j][m] for m in eligibility[j]), round(rng.uniform(low, high))) for j in jobs
    }
    return {
        "problem_id": f"{SCHED_PREFIX}_SEED_{seed}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing,
        "job_eligibility": eligibility,
        "due_dates": due_dates,
        "metadata": {"generator": GENERATOR_VERSION, "seed": seed, "synthetic": True},
    }


def generate_allocation(seed: int) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """50 görev × 10 kaynak CRA problemi ve yapıcı olurlu tanık ataması (görev → kaynak)."""
    rng = random.Random(instance_seed("allocation", seed))
    tasks = [f"T_{i:03d}" for i in range(ALLOC_TASKS)]
    resources = [f"R_{j:03d}" for j in range(ALLOC_RESOURCES)]
    per_resource = ALLOC_TASKS // ALLOC_RESOURCES

    available_skills = {r: sorted(rng.sample(SKILL_VOCABULARY, k=rng.randint(3, 5))) for r in resources}
    task_workload: Dict[str, int] = {}
    required_skills: Dict[str, List[str]] = {}
    witness: Dict[str, str] = {}
    for r_idx, r in enumerate(resources):
        for t in tasks[r_idx * per_resource:(r_idx + 1) * per_resource]:
            task_workload[t] = rng.randint(1, 4)
            n_req = rng.randint(0, min(2, len(available_skills[r])))
            required_skills[t] = sorted(rng.sample(available_skills[r], n_req))
            witness[t] = r

    cost_matrix: Dict[str, Dict[str, float]] = {}
    for t in tasks:
        cost_matrix[t] = {r: round(rng.uniform(10.0, 50.0), 1) for r in resources}
        cost_matrix[t]["DROP"] = ALLOC_DROP_COST

    problem = {
        "problem_id": f"{ALLOC_PREFIX}_SEED_{seed}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": {r: ALLOC_CAPACITY for r in resources},
        "cost_matrix": cost_matrix,
        "drop_enabled": True,
        "drop_option": "DROP",
        "required_skills": required_skills,
        "available_skills": available_skills,
        "task_workload": task_workload,
        "min_workload": {r: ALLOC_MIN_WORKLOAD for r in resources},
        "max_workload": {r: ALLOC_MAX_WORKLOAD for r in resources},
        "metadata": {"generator": GENERATOR_VERSION, "seed": seed, "synthetic": True,
                     "skill_vocabulary": list(SKILL_VOCABULARY)},
    }
    return problem, witness


def serialize(problem: Dict[str, Any]) -> bytes:
    """Kanonik bayt biçimi: sıralı anahtarlar, ASCII, 1 boşluk girinti, sonda satır sonu."""
    return (json.dumps(problem, sort_keys=True, ensure_ascii=True, indent=1) + "\n").encode("ascii")


def build_all() -> Dict[str, bytes]:
    """Dosya adı → bayt; sıra sabittir (önce çizelgeleme, sonra atama; tohum artan)."""
    out: Dict[str, bytes] = {}
    for seed in SEEDS:
        p = generate_scheduling(seed)
        out[f"{p['problem_id']}.json"] = serialize(p)
    for seed in SEEDS:
        p, _ = generate_allocation(seed)
        out[f"{p['problem_id']}.json"] = serialize(p)
    return out


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="K4 temsilî yük üreteci (qit-k4-payload-v1)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path, help="çıktı dizini (yazar)")
    g.add_argument("--check", type=Path, help="dizindeki dosyaları yeniden üretimle karşılaştır")
    args = ap.parse_args(argv)
    files = build_all()
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, body in files.items():
            (args.out / name).write_bytes(body)
    target = args.out or args.check
    status = 0
    present = {p.name for p in target.glob("K4_*.json")}
    for name in sorted(present - set(files)):
        print(f"FAZLA {name}", file=sys.stderr)
        status = 1
    for name, body in files.items():
        path = target / name
        if not path.is_file():
            print(f"EKSİK {name}", file=sys.stderr)
            status = 1
            continue
        if path.read_bytes() != body:
            print(f"FARKLI {name}", file=sys.stderr)
            status = 1
            continue
        print(f"{hashlib.sha256(body).hexdigest()}  {name}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
