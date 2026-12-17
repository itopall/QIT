"""#507 realistic synthetic pilot (SP): exogenous event stream generator, version ``qit-507-sp-v1``.

Protocol: docs/reports/507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md (§3). One history is one seeded stream of
job arrivals (with family, eligibility, processing times, due date and rush flag) and machine
breakdowns (start, repair duration). The stream is exogenous: it is generated once, it does not depend on
any arm, and the four arms see the same stream.

Rounding rule (§3.3, applied here once): arrival instants, breakdown starts, repair durations and due
dates come from continuous values and are rounded to the minute with ``round``; every duration is at least
one minute. The simulator and the arms only see these integers.

Pure and deterministic: no solver is called, nothing is written. Forbidden seeds (§3.4) are refused.
Synthetic data only: no result built on this stream supports a claim about a real company.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

GENERATOR_VERSION = "qit-507-sp-v1"

# --- Pre-registered design (§3) -------------------------------------------------------------------

MACHINES: Tuple[str, ...] = ("M1", "M2", "M3", "M4")  # P3
FAMILIES: Tuple[str, ...] = ("F1", "F2", "F3", "F4")  # P6
SHIFT_MINUTES = 480  # 8 h shift (§3.1)
PERIOD_MINUTES = 4800  # one week = 5 days x 2 shifts x 8 h of working time (§3.1, P16)
PERIODS = 10  # 2 warm-up + 8 counted weeks (§3.1)
WARMUP_PERIODS = 2  # P15

ELIGIBILITY_PROBABILITY = 0.8  # P5
BASE_UNITS = (10, 100)  # P4: base_j ~ randint(10, 100) x 6 minutes
BASE_SCALE = 6
SPEED_RANGE = (0.8, 1.2)  # P4: machine speed factor f_m
NOISE_RANGE = (0.9, 1.1)  # P4: per (job, machine) noise
SETUP_UNITS = (2, 10)  # P6: s(f, g) ~ randint(2, 10) x 6 minutes for f != g
RUSH_SHARE = 0.10  # P8
RUSH_ALLOWANCE = 1.5  # P8: c_rush
MEAN_TIME_BETWEEN_FAILURES = 4800.0  # P9, working minutes per machine
MEAN_REPAIR = 120.0  # P10
MAX_REPAIR = 960.0  # P10 truncation

# Expected processing time on eligible machines: E[base] x E[f_m] x E[noise] = 55 x 6 x 1 x 1 (P2).
EXPECTED_PROCESSING = 330.0
# Nominal availability A = MTBF / (MTBF + MTTR) (P2, P10).
NOMINAL_AVAILABILITY = MEAN_TIME_BETWEEN_FAILURES / (MEAN_TIME_BETWEEN_FAILURES + MEAN_REPAIR)

RHO_LEVELS: Tuple[float, ...] = (0.80, 0.90)  # §3.2
TIGHTNESS_LEVELS: Tuple[str, ...] = ("loose", "tight")  # §3.2
# Flow allowance c per tightness label (P7). KALİBRE: set only on calibration seeds (§3.4 band check);
# every change is a calibration decision written into the protocol before the seal.
ALLOWANCE: Dict[str, float] = {"loose": 6.0, "tight": 3.0}
# Arrival rate multiplier per cell (P2). KALİBRE: 1.0 is the starting value rho x m x A / E[p].
LAMBDA_MULTIPLIER: Dict[Tuple[float, str], float] = {
    (rho, tight): 1.0 for rho in RHO_LEVELS for tight in TIGHTNESS_LEVELS
}

# --- Seed plan (§3.4) -----------------------------------------------------------------------------

FORBIDDEN_SEEDS = frozenset(
    list(range(1, 91)) + list(range(101, 107)) + list(range(9001, 9004)) + list(range(9101, 9104))
)
SMOKE_SEEDS: Tuple[int, ...] = (9201, 9202, 9203)
CALIBRATION_SEEDS: Tuple[int, ...] = tuple(range(5001, 5013))  # 3 per cell
EVALUATION_SEEDS: Tuple[int, ...] = tuple(range(5101, 5149))  # 12 per cell (K3 (c1), PR #510)
EVALUATION_PER_CELL = 12
SEED_SETS: Dict[str, Tuple[int, ...]] = {
    "smoke": SMOKE_SEEDS,
    "calibration": CALIBRATION_SEEDS,
    "evaluation": EVALUATION_SEEDS,
}


class ForbiddenSeedError(ValueError):
    """The seed belongs to another study (§3.4)."""


@dataclass(frozen=True)
class Cell:
    rho: float
    tightness: str
    c: float

    def label(self) -> str:
        return f"rho={self.rho:.2f}|tightness={self.tightness}"


def make_cell(rho: float, tightness: str, c: Optional[float] = None) -> Cell:
    if rho not in RHO_LEVELS:
        raise ValueError(f"rho must be one of {RHO_LEVELS}, got {rho!r}")
    if tightness not in TIGHTNESS_LEVELS:
        raise ValueError(f"tightness must be one of {TIGHTNESS_LEVELS}, got {tightness!r}")
    return Cell(rho, tightness, float(ALLOWANCE[tightness] if c is None else c))


CELLS: Tuple[Cell, ...] = tuple(make_cell(rho, t) for rho in RHO_LEVELS for t in TIGHTNESS_LEVELS)


def cell_for_seed(seed: int) -> Cell:
    """Seed -> cell. Calibration: blocks of 3; evaluation: blocks of 12; smoke: round robin (§9)."""
    if seed in CALIBRATION_SEEDS:
        return CELLS[(seed - CALIBRATION_SEEDS[0]) // 3]
    if seed in EVALUATION_SEEDS:
        return CELLS[(seed - EVALUATION_SEEDS[0]) // EVALUATION_PER_CELL]
    if seed in SMOKE_SEEDS:
        return CELLS[(seed - SMOKE_SEEDS[0]) % len(CELLS)]
    raise ValueError(f"seed {seed} is in no SP seed set")


def check_seed(seed: int) -> None:
    if type(seed) is not int or seed < 0:
        raise ValueError(f"seed must be a non-negative int, got {seed!r}")
    if seed in FORBIDDEN_SEEDS:
        raise ForbiddenSeedError(f"seed {seed} belongs to another study (§3.4) and is refused")


def history_rng_seed(cell: Cell, seed: int) -> int:
    """§3.3: sha256 of version, rho, tightness label and seed; c is not part of it."""
    text = f"{GENERATOR_VERSION}|rho={cell.rho:.2f}|tightness={cell.tightness}|seed={seed}"
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


def history_id(cell: Cell, seed: int) -> str:
    return f"507|{cell.label()}|seed={seed}"


# --- Stream ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Job:
    job_id: str
    arrival: int
    family: str
    processing_times: Dict[str, int]  # eligible machines only
    due: int
    rush: bool
    mean_processing: float


@dataclass(frozen=True)
class Breakdown:
    machine: str
    start: int
    duration: int

    @property
    def end(self) -> int:
        return self.start + self.duration


@dataclass(frozen=True)
class ExogenousStream:
    version: str
    history_id: str
    seed: int
    rng_seed: int
    cell: Cell
    horizon: int
    machines: Tuple[str, ...]
    families: Tuple[str, ...]
    setup: Dict[str, Dict[str, int]]  # setup[f][g], s(f, f) = 0, machine-independent (P6)
    speed: Dict[str, float]
    arrival_rate: float
    jobs: Tuple[Job, ...]
    breakdowns: Tuple[Breakdown, ...]
    params: Dict[str, Any] = field(default_factory=dict)

    def job(self, job_id: str) -> Job:
        return self._index()[job_id]

    def _index(self) -> Dict[str, Job]:
        cache = self.__dict__.get("_job_index")
        if cache is None:
            cache = {j.job_id: j for j in self.jobs}
            object.__setattr__(self, "_job_index", cache)
        return cache

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("_job_index", None)
        return data


def stream_sha256(stream: ExogenousStream) -> str:
    payload = json.dumps(stream.to_dict(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def arrival_rate(cell: Cell) -> float:
    """P2: lambda = rho x m x A / E[p] jobs per working minute, times the calibrated multiplier."""
    base = cell.rho * len(MACHINES) * NOMINAL_AVAILABILITY / EXPECTED_PROCESSING
    return base * LAMBDA_MULTIPLIER[(cell.rho, cell.tightness)]


def generate_history(cell: Cell, seed: int, *, periods: int = PERIODS,
                     rate: Optional[float] = None) -> ExogenousStream:
    """Generate one exogenous history; deterministic in (cell rho, cell tightness, seed, c, rate).

    Draw order (fixed): machine speeds, family setup matrix, then two sub-seeds from the master stream,
    one for arrivals and one for breakdowns. A change of the arrival rate (P2 calibration) therefore
    leaves the breakdowns unchanged, and a change of c (P7 calibration) changes only due dates.
    """
    check_seed(seed)
    if periods < 1:
        raise ValueError("periods must be >= 1")
    horizon = periods * PERIOD_MINUTES
    lam = arrival_rate(cell) if rate is None else float(rate)
    if not lam > 0:
        raise ValueError("arrival rate must be positive")
    rng_seed = history_rng_seed(cell, seed)
    master = random.Random(rng_seed)

    speed = {m: master.uniform(*SPEED_RANGE) for m in MACHINES}
    setup: Dict[str, Dict[str, int]] = {f: {} for f in FAMILIES}
    for f in FAMILIES:
        for g in FAMILIES:
            setup[f][g] = 0 if f == g else master.randint(*SETUP_UNITS) * BASE_SCALE
    arrival_rng = random.Random(master.getrandbits(64))
    failure_rng = random.Random(master.getrandbits(64))

    jobs: List[Job] = []
    t = 0.0
    while True:
        t += arrival_rng.expovariate(lam)
        arrival = round(t)
        if arrival >= horizon:
            break
        base = arrival_rng.randint(*BASE_UNITS) * BASE_SCALE
        eligible = [m for m in MACHINES if arrival_rng.random() < ELIGIBILITY_PROBABILITY]
        if not eligible:
            eligible = [arrival_rng.choice(MACHINES)]
        times = {m: max(1, round(base * speed[m] * arrival_rng.uniform(*NOISE_RANGE))) for m in eligible}
        family = arrival_rng.choice(FAMILIES)
        rush = arrival_rng.random() < RUSH_SHARE
        mean_p = sum(times.values()) / len(times)
        allowance = RUSH_ALLOWANCE if rush else cell.c
        due = round(t + allowance * mean_p)
        jobs.append(Job(f"J{len(jobs) + 1:05d}", arrival, family, times, due, rush, mean_p))

    breakdowns: List[Breakdown] = []
    for m in MACHINES:
        free = 0  # integer end of the previous repair
        while True:
            # At least one minute between a repair end and the next failure (#509 N1): a failure at the
            # very minute a repair ends would hit an interrupted job at its resume instant.
            start = free + max(1, round(failure_rng.expovariate(1.0 / MEAN_TIME_BETWEEN_FAILURES)))
            repair = min(MAX_REPAIR, failure_rng.expovariate(1.0 / MEAN_REPAIR))
            if start >= horizon:
                break
            duration = max(1, round(repair))
            breakdowns.append(Breakdown(m, start, duration))
            free = start + duration
    breakdowns.sort(key=lambda b: (b.start, b.machine))

    params = {
        "rho": cell.rho, "tightness": cell.tightness, "c": cell.c, "c_rush": RUSH_ALLOWANCE,
        "rush_share": RUSH_SHARE, "lambda_multiplier": LAMBDA_MULTIPLIER[(cell.rho, cell.tightness)],
        "mtbf": MEAN_TIME_BETWEEN_FAILURES, "mean_repair": MEAN_REPAIR, "max_repair": MAX_REPAIR,
        "periods": periods, "period_minutes": PERIOD_MINUTES, "shift_minutes": SHIFT_MINUTES,
    }
    return ExogenousStream(
        version=GENERATOR_VERSION, history_id=history_id(cell, seed), seed=seed, rng_seed=rng_seed,
        cell=cell, horizon=horizon, machines=MACHINES, families=FAMILIES, setup=setup, speed=speed,
        arrival_rate=lam, jobs=tuple(jobs), breakdowns=tuple(breakdowns), params=params,
    )


def iter_histories(seed_set: str) -> Iterator[Tuple[Cell, int]]:
    """(cell, seed) pairs of a seed set, in seed order. Generates nothing."""
    for seed in SEED_SETS[seed_set]:
        yield cell_for_seed(seed), seed
