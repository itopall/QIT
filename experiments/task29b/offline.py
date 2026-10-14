"""Task 29B: small, offline scheduling QUBO and deterministic classical controls."""

from __future__ import annotations

import hashlib
import itertools
import json
import platform
import resource
import time
from pathlib import Path

from scripts.task28a_pilot_oracle import check_schedule

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures/task28a"


def candidates(problem: dict, threshold: int) -> list[tuple[str, str, int, int]]:
    """Prune only by unary hard constraints; all intervals are half open."""
    if not 0 <= threshold <= problem["horizon"]:
        raise ValueError("threshold outside canonical horizon")
    result = []
    for job in problem["jobs"]:
        for machine in problem["job_eligibility"][job]:
            duration = problem["processing_times"][job][machine]
            calendar = problem["machine_calendars"][machine]
            for start in range(problem["release_times"][job], threshold - duration + 1):
                end = start + duration
                if (any(left <= start and end <= right for left, right in calendar["available"])
                        and all(end <= left or right <= start for left, right in calendar["maintenance"])):
                    result.append((job, machine, start, end))
    return result


def overlap(a: tuple, b: tuple) -> bool:
    return a[1] == b[1] and a[2] < b[3] and b[2] < a[3]


def build(problem: dict, threshold: int) -> dict:
    variables = candidates(problem, threshold)
    linear = [-1] * len(variables)
    quadratic: dict[tuple[int, int], int] = {}
    onehot_pairs = conflict_pairs = 0
    for i, a in enumerate(variables):
        for k in range(i + 1, len(variables)):
            b = variables[k]
            coefficient = 0
            if a[0] == b[0]:
                coefficient += 2
                onehot_pairs += 1
            if a[0] != b[0] and overlap(a, b):
                coefficient += 1
                conflict_pairs += 1
            if coefficient:
                quadratic[i, k] = coefficient
    return {"variables": variables, "constant": len(problem["jobs"]),
            "linear": linear, "quadratic": quadratic,
            "onehot_pairs": onehot_pairs, "conflict_pairs": conflict_pairs}


def energy(model: dict, mask: int) -> int:
    value = model["constant"]
    for i, coefficient in enumerate(model["linear"]):
        if mask >> i & 1:
            value += coefficient
    for (i, k), coefficient in model["quadratic"].items():
        if mask >> i & 1 and mask >> k & 1:
            value += coefficient
    return value


def choices_to_mask(indices: tuple[int, ...]) -> int:
    return sum(1 << i for i in indices)


def oracle(problem: dict, threshold: int, variables: list[tuple]) -> dict:
    """Enumerate raw eligible integer starts and validate without encoding rules."""
    groups = []
    for job in problem["jobs"]:
        rows = []
        for machine in problem["job_eligibility"][job]:
            duration = problem["processing_times"][job][machine]
            for start in range(problem["release_times"][job], threshold - duration + 1):
                rows.append({"job_id": job, "machine_id": machine,
                             "start_time": start, "completion_time": start + duration})
        groups.append(rows)
    index = {row: i for i, row in enumerate(variables)}
    checked = feasible = 0
    witness = None
    feasible_masks = set()
    for schedule in itertools.product(*groups):
        checked += 1
        if not check_schedule(problem, schedule):
            feasible += 1
            keys = [(row["job_id"], row["machine_id"], row["start_time"],
                     row["completion_time"]) for row in schedule]
            if any(key not in index for key in keys):
                raise AssertionError("calendar pruning removed a feasible choice")
            mask = choices_to_mask(tuple(index[key] for key in keys))
            feasible_masks.add(mask)
            if witness is None:
                witness = list(schedule)
    return {"checked": checked, "feasible": feasible,
            "feasible_masks": feasible_masks, "witness": witness}


def controls(problem: dict, threshold: int, variables: list[tuple]) -> dict:
    """Deterministic earliest-finish greedy and complete depth-first backtracking."""
    groups = {job: [row for row in variables if row[0] == job] for job in problem["jobs"]}
    order = sorted(problem["jobs"], key=lambda job: (len(groups[job]), job))
    selected = []
    for job in order:
        ranked = sorted(groups[job], key=lambda row: (row[3], row[2], row[1]))
        found = next((row for row in ranked if all(not overlap(row, other) for other in selected)), None)
        if found is None:
            break
        selected.append(found)
    greedy = len(selected) == len(order)
    selected.clear()
    nodes = 0
    witness = None

    def dfs(depth: int) -> bool:
        nonlocal nodes, witness
        nodes += 1
        if depth == len(order):
            witness = list(selected)
            return True
        for row in sorted(groups[order[depth]], key=lambda item: (item[3], item[2], item[1])):
            if all(not overlap(row, other) for other in selected):
                selected.append(row)
                if dfs(depth + 1):
                    return True
                selected.pop()
        return False

    dfs(0)
    return {"greedy_feasible": greedy, "backtracking_feasible": witness is not None,
            "backtracking_nodes": nodes, "backtracking_witness": witness}


def run() -> dict:
    output = {"start_head": "2f8d06d28559a2a0e066847a0e1bb0f962144675",
              "python": platform.python_version(), "platform": platform.platform(),
              "seed": None, "randomness": False, "runs": []}
    for fixture in ("base", "variant_a", "variant_b"):
        path = FIXTURES / fixture / "canonical.json"
        data = path.read_bytes()
        problem = json.loads(data)
        canonical_bytes = json.dumps(problem, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()
        canonical_digest = hashlib.sha256(canonical_bytes).hexdigest()
        manifest = json.loads((FIXTURES / "sha256.json").read_text())
        if (hashlib.sha256(data).hexdigest() != manifest[fixture]["files"]["canonical.json"]
                or canonical_digest != manifest[fixture]["canonical_sha256"]):
            raise AssertionError("fixture digest mismatch")
        for threshold in range(9, 13):
            started = time.perf_counter_ns()
            initial_usage = resource.getrusage(resource.RUSAGE_SELF)
            model = build(problem, threshold)
            variables = model["variables"]
            independent = oracle(problem, threshold, variables)
            control = controls(problem, threshold, variables)
            zero_masks = set()
            minimum = None
            # Exhaust all binary strings, including non-one-hot states.
            for mask in range(1 << len(variables)):
                e = energy(model, mask)
                minimum = e if minimum is None else min(minimum, e)
                if e == 0:
                    zero_masks.add(mask)
            false_positive = zero_masks - independent["feasible_masks"]
            false_negative = independent["feasible_masks"] - zero_masks
            if minimum is None or minimum < 0 or false_positive or false_negative:
                raise AssertionError((fixture, threshold, minimum, false_positive, false_negative))
            if (bool(zero_masks) != control["backtracking_feasible"]
                    or (control["greedy_feasible"] and not zero_masks)):
                raise AssertionError("classical control mismatch")
            elapsed = (time.perf_counter_ns() - started) / 1e9
            usage = resource.getrusage(resource.RUSAGE_SELF)
            output["runs"].append({"fixture": fixture, "threshold": threshold,
                "fixture_file_sha256": hashlib.sha256(data).hexdigest(),
                "fixture_canonical_sha256": canonical_digest,
                "variables": len(variables), "binary_states": 1 << len(variables),
                "linear_terms": len(model["linear"]), "quadratic_terms": len(model["quadratic"]),
                "onehot_pairs": model["onehot_pairs"], "conflict_pairs": model["conflict_pairs"],
                "oracle_combinations": independent["checked"], "oracle_feasible": independent["feasible"],
                "zero_energy_states": len(zero_masks), "minimum_energy": minimum,
                "false_positive": len(false_positive), "false_negative": len(false_negative),
                "witness": independent["witness"],
                "controls": {key: value for key, value in control.items() if key != "backtracking_witness"},
                "wall_seconds": elapsed,
                "process_user_seconds": usage.ru_utime - initial_usage.ru_utime,
                "process_system_seconds": usage.ru_stime - initial_usage.ru_stime,
                "process_max_rss_kib": usage.ru_maxrss})
    return output


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
