"""#380 synthetic benchmark runner: CP-SAT ``min_tardy_jobs`` against the EDD and SPT dispatching rules.

Pre-registration: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md. One instance runs in one
child process under a 512 MiB ``RLIMIT_AS``; the child runs EDD, SPT and CP-SAT in that order and
prints one JSON line per arm, so the baselines survive a CP-SAT crash. Every schedule is checked with
``validate_scheduling_candidate`` and all metrics come from the validator, never from the solver.

The output is an append-only JSONL file; a restart skips the instances already recorded.
Synthetic data only: no result of this runner supports a claim about a real company's value.

Usage (timed runs go through flock, see the protocol §4):
    /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B \
        /abs/scripts/run_380_synthetic_on_time.py --out /abs/reports/380_synthetic_on_time/results.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_380_synthetic_instances import (  # noqa: E402
    DEVELOPMENT_SEEDS,
    EVALUATION_SEEDS,
    GENERATOR_VERSION,
    generate_instance,
    instance_sha256,
    iter_specs,
)

ARMS = ("EDD", "SPT", "CP_SAT")
OBJECTIVE = "min_tardy_jobs"
CP_SAT_TIME_LIMIT = 10.0
CP_SAT_WORKERS = 1
RLIMIT_AS_BYTES = 512 * 1024 * 1024
WORKER_GRACE_SECONDS = 60.0


def _limit_address_space() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (RLIMIT_AS_BYTES, RLIMIT_AS_BYTES))


def run_arm(problem: Any, arm: str, time_limit: float) -> Dict[str, Any]:
    """Run one arm on a parsed problem and return validator-derived metrics; never raises."""
    from qit_solver.dispatching import solve_scheduling_edd, solve_scheduling_spt
    from qit_solver.scheduling import solve_scheduling_cp_sat, validate_scheduling_candidate

    out: Dict[str, Any] = {"arm": arm, "status": "FAILED", "error": None, "seconds": None}
    t0 = time.perf_counter()
    try:
        if arm == "EDD":
            candidate = solve_scheduling_edd(problem, OBJECTIVE)
        elif arm == "SPT":
            candidate = solve_scheduling_spt(problem, OBJECTIVE)
        elif arm == "CP_SAT":
            candidate = solve_scheduling_cp_sat(
                problem, {"objective": OBJECTIVE, "time_limit": time_limit, "num_workers": CP_SAT_WORKERS}
            )
        else:
            raise ValueError(f"Unknown arm: {arm!r}")
        out["seconds"] = time.perf_counter() - t0
        report = validate_scheduling_candidate(problem, candidate, OBJECTIVE)
        out["validation_status"] = report.validation_status
        if report.validation_status != "VALID":
            out["error"] = f"VALIDATION_{report.validation_status}: {report.error_messages[:3]}"
            return out
        out.update({
            "status": "OK",
            "tardy_jobs_count": report.metrics["tardy_jobs_count"],
            "total_tardiness": report.metrics["total_tardiness"],
            "makespan": report.metrics["makespan"],
        })
        if arm == "CP_SAT":
            meta = candidate.metadata
            out.update({
                "solver_status": meta.get("solver_status"),
                "is_optimal": meta.get("is_optimal"),
                "best_objective_bound": meta.get("best_objective_bound"),
                "tie_breaker_status": meta.get("tie_breaker_status"),
                "solver_wall_clock": meta.get("wall_clock_runtime"),
            })
    except MemoryError:
        out["seconds"] = time.perf_counter() - t0
        out["error"] = "MEMORY_ERROR"
    except Exception as exc:  # the failure is recorded, not hidden (protocol §6)
        out["seconds"] = time.perf_counter() - t0
        out["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    return out


def worker_main(spec_json: str, time_limit: float) -> int:
    from qit_solver.scheduling import parse_scheduling_dict

    spec = json.loads(spec_json)
    data = generate_instance(spec["n"], spec["m"], spec["tf"], spec["setup"], spec["seed"])
    print(json.dumps({"instance_sha256": instance_sha256(data)}), flush=True)
    problem = parse_scheduling_dict(data)
    for arm in ARMS:
        print(json.dumps(run_arm(problem, arm, time_limit)), flush=True)
    return 0


def run_instance_subprocess(spec: Dict[str, Any], time_limit: float) -> Dict[str, Any]:
    """Run one instance in a child process under RLIMIT_AS; return the parsed lines and exit state."""
    cmd = [sys.executable, "-E", "-B", str(Path(__file__).resolve()), "--worker", json.dumps(spec),
           "--time-limit", str(time_limit)]
    timed_out = False
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, preexec_fn=_limit_address_space,
                              timeout=time_limit + WORKER_GRACE_SECONDS)
        stdout, returncode, stderr = proc.stdout, proc.returncode, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = ""
        returncode = None
    lines: List[Dict[str, Any]] = []
    for raw in stdout.splitlines():
        try:
            lines.append(json.loads(raw))
        except ValueError:
            continue
    return {"lines": lines, "returncode": returncode, "timed_out": timed_out, "stderr_tail": stderr[-300:]}


def build_record(spec: Dict[str, Any], worker: Dict[str, Any], time_limit: float) -> Dict[str, Any]:
    """Turn worker output into one result record; an arm the worker never reported is FAILED."""
    sha = next((x["instance_sha256"] for x in worker["lines"] if "instance_sha256" in x), None)
    reported = {x["arm"]: x for x in worker["lines"] if "arm" in x}
    reason = "WORKER_TIMEOUT" if worker["timed_out"] else f"WORKER_EXIT_{worker['returncode']}"
    arms: Dict[str, Any] = {}
    for arm in ARMS:
        arms[arm] = reported.get(arm) or {"arm": arm, "status": "FAILED", "error": reason, "seconds": None}
    return {
        **spec,
        "generator_version": GENERATOR_VERSION,
        "instance_sha256": sha,
        "objective": OBJECTIVE,
        "cp_sat_time_limit": time_limit,
        "cp_sat_workers": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "worker_returncode": worker["returncode"],
        "worker_timed_out": worker["timed_out"],
        "worker_stderr_tail": worker["stderr_tail"] if worker["returncode"] not in (0,) else "",
        "arms": arms,
    }


def load_done(out_path: Path) -> List[str]:
    if not out_path.exists():
        return []
    done = []
    with out_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                done.append(json.loads(line)["instance_id"])
    return done


def run_campaign(
    specs: Iterable[Dict[str, Any]],
    out_path: Path,
    time_limit: float = CP_SAT_TIME_LIMIT,
    executor: Callable[[Dict[str, Any], float], Dict[str, Any]] = run_instance_subprocess,
    log: Callable[[str], None] = print,
) -> Dict[str, int]:
    """Run every spec not yet in ``out_path``; append one JSON line per instance (fsync'ed)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set(load_done(out_path))
    counts = {"skipped_already_done": 0, "run": 0}
    with out_path.open("a", encoding="utf-8") as handle:
        for spec in specs:
            if spec["instance_id"] in done:
                counts["skipped_already_done"] += 1
                continue
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            load1 = os.getloadavg()[0]
            record = build_record(spec, executor(spec, time_limit), time_limit)
            record["started_utc"] = started
            record["loadavg_1m_before"] = load1
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
            done.add(spec["instance_id"])
            counts["run"] += 1
            cp = record["arms"]["CP_SAT"]
            log(f"[{counts['run'] + counts['skipped_already_done']:3d}] {spec['instance_id']} "
                f"EDD={record['arms']['EDD'].get('tardy_jobs_count')} SPT={record['arms']['SPT'].get('tardy_jobs_count')} "
                f"CP={cp.get('tardy_jobs_count')} ({cp.get('solver_status') or cp.get('error')}, "
                f"{cp.get('seconds') if cp.get('seconds') is None else round(cp['seconds'], 2)}s)")
    return counts


def _git_head() -> Optional[str]:
    try:
        return subprocess.run(["/usr/bin/git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return None


def _cpu_model() -> Optional[str]:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seeds", choices=("evaluation", "development"), default="evaluation")
    parser.add_argument("--time-limit", type=float, default=CP_SAT_TIME_LIMIT)
    parser.add_argument("--limit", type=int, default=None, help="development only: run the first N specs")
    parser.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.worker is not None:
        return worker_main(args.worker, args.time_limit)
    if args.out is None:
        parser.error("--out is required")
    if args.seeds == "evaluation" and (args.limit is not None or args.time_limit != CP_SAT_TIME_LIMIT):
        parser.error("the evaluation run is pre-registered: --limit and a different --time-limit are development only")

    specs = list(iter_specs(EVALUATION_SEEDS if args.seeds == "evaluation" else DEVELOPMENT_SEEDS))
    if args.limit is not None:
        specs = specs[: args.limit]
    import ortools

    t0 = time.time()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    counts = run_campaign(specs, args.out, args.time_limit)
    manifest = {
        "issue": 380,
        "generator_version": GENERATOR_VERSION,
        "seed_set": args.seeds,
        "planned_instances": len(specs),
        "counts_this_invocation": counts,
        "recorded_instances": len(load_done(args.out)),
        "cp_sat_time_limit": args.time_limit,
        "cp_sat_workers": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "git_head": _git_head(),
        "python": platform.python_version(),
        "ortools": ortools.__version__,
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "kernel": platform.release(),
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    manifest_path = args.out.with_name(args.out.stem + ".manifest.jsonl")
    with manifest_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, sort_keys=True) + "\n")
    print(json.dumps(manifest, sort_keys=True, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
