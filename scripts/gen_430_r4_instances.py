"""#430 R4 synthetic benchmark: instance generator with machine calendars and two-stage routes (qit-430-r4-v1).

Pre-registration: docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_PROTOCOL.md §3. Each instance starts
from the first run's generator (``qit-380-synth-v1``, tightness 0.4, same seed ``k``), so the four
route x calendar variants of one (n, m, setup, k) share their jobs, processing times, eligibility,
setup matrix and due dates. A separate random stream, seeded from this generator's version and the
full cell, then
- splits every job into two operations (route=2): operation 1 keeps a random share 0.3..0.7 of the
  job's processing time and its eligibility, operation 2 the rest on a freshly drawn eligible set,
  operation 2 after operation 1; with setups, operation 1 keeps the job's family and operation 2
  draws one;
- adds a machine calendar (cal=1): one availability interval [0, horizon) and a 10-unit maintenance
  break every 120 units, at a random offset per machine; the horizon is
  ``HORIZON_FACTOR`` x (sum of shortest processing times + one largest setup per operation) / m,
  rounded up to a whole period.
The draw order below is part of the protocol; changing it changes every instance. Synthetic data
only: nothing produced here supports a claim about a real company's value.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_380_synthetic_instances import SETUP_FAMILIES, generate_instance as generate_base  # noqa: E402

GENERATOR_VERSION = "qit-430-r4-v1"
JOB_COUNTS: Tuple[int, ...] = (20, 50, 100)
MACHINE_COUNTS: Tuple[int, ...] = (3, 6)
TIGHTNESS = 0.4
SETUP_LEVELS: Tuple[bool, ...] = (False, True)
ROUTE_LEVELS: Tuple[int, ...] = (1, 2)
CALENDAR_LEVELS: Tuple[bool, ...] = (False, True)
EVALUATION_SEEDS: Tuple[int, ...] = tuple(range(31, 41))
DEVELOPMENT_SEEDS: Tuple[int, ...] = (9101, 9102, 9103)
ELIGIBILITY_PROBABILITY = 0.8
SPLIT_SHARE = (0.3, 0.7)
MAINTENANCE_PERIOD = 120
MAINTENANCE_LENGTH = 10
HORIZON_FACTOR = 4


def cell_id(n: int, m: int, setup: bool, route: int, calendar: bool) -> str:
    return f"n={n}|m={m}|tf={TIGHTNESS}|setup={1 if setup else 0}|route={route}|cal={1 if calendar else 0}"


def instance_seed(n: int, m: int, setup: bool, route: int, calendar: bool, k: int) -> int:
    text = f"{GENERATOR_VERSION}|{cell_id(n, m, setup, route, calendar)}|seed={k}"
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


def _split_routes(problem: Dict[str, Any], rng: random.Random, setup: bool) -> None:
    machines = problem["machines"]
    families = problem.get("setup_families", {})
    operations: List[Dict[str, Any]] = []
    op_families: Dict[str, str] = {}
    for j in problem["jobs"]:
        times = problem["processing_times"][j]
        share = rng.uniform(*SPLIT_SHARE)
        first = {mm: max(1, round(times[mm] * share)) for mm in machines}
        second_eligible = [mm for mm in machines if rng.random() < ELIGIBILITY_PROBABILITY] or [rng.choice(machines)]
        operations.append({
            "operation_id": f"{j}-1", "job_id": j,
            "processing_times": {mm: first[mm] for mm in problem["job_eligibility"][j]},
        })
        operations.append({
            "operation_id": f"{j}-2", "job_id": j,
            "processing_times": {mm: max(1, times[mm] - first[mm]) for mm in second_eligible},
            "predecessors": [f"{j}-1"],
        })
        if setup:
            op_families[f"{j}-1"] = families[j]
            op_families[f"{j}-2"] = rng.choice(SETUP_FAMILIES)
    del problem["processing_times"], problem["job_eligibility"]
    problem["operations"] = operations
    if setup:
        problem["setup_families"] = op_families


def _add_calendar(problem: Dict[str, Any], rng: random.Random) -> None:
    machines = problem["machines"]
    if "operations" in problem:
        shortest = [min(op["processing_times"].values()) for op in problem["operations"]]
    else:
        shortest = [min(problem["processing_times"][j][mm] for mm in problem["job_eligibility"][j])
                    for j in problem["jobs"]]
    largest_setup = max((max(row.values()) for row in problem.get("setup_times", {}).values()), default=0)
    load = (sum(shortest) + len(shortest) * largest_setup) / len(machines)
    horizon = int(math.ceil(HORIZON_FACTOR * load / MAINTENANCE_PERIOD)) * MAINTENANCE_PERIOD
    calendars: Dict[str, Any] = {}
    for mm in machines:
        offset = rng.randrange(MAINTENANCE_PERIOD - MAINTENANCE_LENGTH)
        breaks = []
        left = offset
        while left + MAINTENANCE_LENGTH <= horizon:
            breaks.append([left, left + MAINTENANCE_LENGTH])
            left += MAINTENANCE_PERIOD
        calendars[mm] = {"available": [[0, horizon]], "maintenance": breaks}
    problem["machine_calendars"] = calendars
    problem["horizon"] = horizon
    problem["time_unit"] = "minute"


def generate_instance(n: int, m: int, setup: bool, route: int, calendar: bool, k: int) -> Dict[str, Any]:
    """Return a problem dict accepted by ``qit_solver.scheduling.parse_scheduling_dict``."""
    problem = generate_base(n, m, TIGHTNESS, setup, k)
    rng = random.Random(instance_seed(n, m, setup, route, calendar, k))
    problem["problem_id"] = f"r4_430_{n}_{m}_{1 if setup else 0}_{route}_{1 if calendar else 0}_{k}"
    if route == 2:
        _split_routes(problem, rng, setup)
    if calendar:
        _add_calendar(problem, rng)
    return problem


def instance_sha256(problem: Dict[str, Any]) -> str:
    canonical = json.dumps(problem, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def iter_specs(seeds: Tuple[int, ...] = EVALUATION_SEEDS) -> Iterator[Dict[str, Any]]:
    """Full-factorial grid in a fixed order; each spec identifies one instance."""
    for n in JOB_COUNTS:
        for m in MACHINE_COUNTS:
            for setup in SETUP_LEVELS:
                for route in ROUTE_LEVELS:
                    for calendar in CALENDAR_LEVELS:
                        for k in seeds:
                            cell = cell_id(n, m, setup, route, calendar)
                            yield {"n": n, "m": m, "setup": setup, "route": route, "calendar": calendar,
                                   "seed": k, "cell": cell, "instance_id": f"{cell}|seed={k}"}
