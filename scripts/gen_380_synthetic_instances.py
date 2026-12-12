"""#380 synthetic benchmark: deterministic parallel-machine instance generator (qit-380-synth-v1).

Pre-registration: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md §3. The draw order below is
part of the protocol; changing it changes every instance. Synthetic data only: nothing produced here
supports a claim about a real company's value.
"""

from __future__ import annotations

import hashlib
import json
import random
from typing import Any, Dict, Iterator, List, Tuple

GENERATOR_VERSION = "qit-380-synth-v1"
JOB_COUNTS: Tuple[int, ...] = (20, 50, 100)
MACHINE_COUNTS: Tuple[int, ...] = (3, 6)
TIGHTNESS_FACTORS: Tuple[float, ...] = (0.2, 0.4, 0.6)
SETUP_LEVELS: Tuple[bool, ...] = (False, True)
EVALUATION_SEEDS: Tuple[int, ...] = tuple(range(1, 11))
DEVELOPMENT_SEEDS: Tuple[int, ...] = (9001, 9002, 9003)
DUE_DATE_RANGE = 0.4  # RDD
ELIGIBILITY_PROBABILITY = 0.8
SETUP_FAMILIES: Tuple[str, ...] = ("F1", "F2", "F3", "F4")


def cell_id(n: int, m: int, tf: float, setup: bool) -> str:
    return f"n={n}|m={m}|tf={tf}|setup={1 if setup else 0}"


def instance_seed(n: int, m: int, tf: float, setup: bool, k: int) -> int:
    text = f"{GENERATOR_VERSION}|{cell_id(n, m, tf, setup)}|seed={k}"
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


def generate_instance(n: int, m: int, tf: float, setup: bool, k: int) -> Dict[str, Any]:
    """Return a problem dict accepted by ``qit_solver.scheduling.parse_scheduling_dict``."""
    rng = random.Random(instance_seed(n, m, tf, setup, k))
    jobs = [f"J{i:03d}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]

    speed = {mm: rng.uniform(0.8, 1.2) for mm in machines}
    processing: Dict[str, Dict[str, int]] = {}
    for j in jobs:
        base = rng.randint(5, 50)
        processing[j] = {mm: max(1, round(base * speed[mm] * rng.uniform(0.9, 1.1))) for mm in machines}

    eligibility: Dict[str, List[str]] = {}
    for j in jobs:
        eligible = [mm for mm in machines if rng.random() < ELIGIBILITY_PROBABILITY]
        if not eligible:
            eligible = [rng.choice(machines)]
        eligibility[j] = eligible

    families: Dict[str, str] = {}
    setup_times: Dict[str, Dict[str, int]] = {}
    mean_setup = 0.0
    if setup:
        families = {j: rng.choice(SETUP_FAMILIES) for j in jobs}
        off_diagonal: List[int] = []
        for f in SETUP_FAMILIES:
            setup_times[f] = {}
            for g in SETUP_FAMILIES:
                if f == g:
                    setup_times[f][g] = 0
                else:
                    setup_times[f][g] = rng.randint(2, 10)
                    off_diagonal.append(setup_times[f][g])
        mean_setup = (sum(off_diagonal) / len(off_diagonal)) * 3.0 / 4.0

    def mean_eligible(j: str) -> float:
        return sum(processing[j][mm] for mm in eligibility[j]) / len(eligibility[j])

    load = (sum(mean_eligible(j) for j in jobs) + n * mean_setup) / m
    low = load * (1.0 - tf - DUE_DATE_RANGE / 2.0)
    high = load * (1.0 - tf + DUE_DATE_RANGE / 2.0)
    due_dates = {
        j: max(min(processing[j][mm] for mm in eligibility[j]), round(rng.uniform(low, high))) for j in jobs
    }

    problem: Dict[str, Any] = {
        "problem_id": f"synth380_{n}_{m}_{tf}_{1 if setup else 0}_{k}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing,
        "job_eligibility": eligibility,
        "due_dates": due_dates,
    }
    if setup:
        problem["setup_families"] = families
        problem["setup_times"] = setup_times
    return problem


def instance_sha256(problem: Dict[str, Any]) -> str:
    canonical = json.dumps(problem, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def iter_specs(seeds: Tuple[int, ...] = EVALUATION_SEEDS) -> Iterator[Dict[str, Any]]:
    """Full-factorial grid in a fixed order; each spec identifies one instance."""
    for n in JOB_COUNTS:
        for m in MACHINE_COUNTS:
            for tf in TIGHTNESS_FACTORS:
                for setup in SETUP_LEVELS:
                    for k in seeds:
                        yield {"n": n, "m": m, "tf": tf, "setup": setup, "seed": k,
                               "cell": cell_id(n, m, tf, setup),
                               "instance_id": f"{cell_id(n, m, tf, setup)}|seed={k}"}
