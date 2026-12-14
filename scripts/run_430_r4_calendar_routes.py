"""#430 R4 synthetic benchmark: warm-started CP-SAT against EDD and SPT on calendars and two-stage routes.

Pre-registration: docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_PROTOCOL.md. Generator
``qit-430-r4-v1`` (route x calendar x setup x n x m, tightness 0.4), evaluation seeds 31..40. One
instance runs in one child process under a 1 GiB ``RLIMIT_AS`` (#451), arms in the order EDD, SPT,
warm CP-SAT, so a CP-SAT crash cannot hide the rule results that were already printed.

The run refuses to start (protocol §8) unless this tree's solver dispatches routes at operation level
and warm-starts the calendar route model with a complete hint: a tree without the #430 calendar
route PR would record failed rule arms on half the grid.

Synthetic data only: no result of this runner supports a claim about a real company's value.

Usage:
    /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B \
        /abs/scripts/run_430_r4_calendar_routes.py --out /abs/reports/430_r4_calendar_routes/results.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_430_r4_instances import (  # noqa: E402
    DEVELOPMENT_SEEDS,
    EVALUATION_SEEDS,
    GENERATOR_VERSION,
    generate_instance,
    instance_sha256,
    iter_specs,
)
from scripts.run_380_synthetic_on_time import _cpu_model, _git_head, load_done  # noqa: E402

OBJECTIVE = "min_tardy_jobs"
CP_SAT_TIME_LIMIT = 10.0
CP_SAT_WORKERS = 2  # explicit for every model, calendar models included (their default is 1)
RLIMIT_AS_BYTES = 1024 * 1024 * 1024  # #451: production default of QIT_HTTP_SOLVER_MEMORY_MB
WORKER_GRACE_SECONDS = 90.0
ARMS: Tuple[str, ...] = ("EDD", "SPT", "CP_SAT")
SOLVER_FILES: Tuple[str, ...] = ("qit_solver/scheduling.py", "qit_solver/dispatching.py")


class PreflightError(RuntimeError):
    """The solver in this tree cannot run the pre-registered arms."""


def _limit_address_space() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (RLIMIT_AS_BYTES, RLIMIT_AS_BYTES))


def run_arm(problem: Any, arm: str, time_limit: float) -> Dict[str, Any]:
    """Run one arm and return validator-derived metrics; never raises."""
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
                problem, {"objective": OBJECTIVE, "time_limit": time_limit, "num_workers": CP_SAT_WORKERS})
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
        meta = candidate.metadata
        if arm == "CP_SAT":
            out.update({
                "solver_status": meta.get("solver_status"),
                "is_optimal": meta.get("is_optimal"),
                "best_objective_bound": meta.get("best_objective_bound"),
                "tie_breaker_status": meta.get("tie_breaker_status"),
                "solver_wall_clock": meta.get("wall_clock_runtime"),
                "warm_start": meta.get("warm_start"),
                # #430 fallback: WARM_START_PLAN when CP-SAT returned no solution within its limits.
                "solution_source": meta.get("solution_source"),
                "warm_start_fallback_reason": meta.get("warm_start_fallback_reason"),
                # Size guard input (estimate, limit, budget in MiB): the guard makes H1 easier (protocol §7).
                "model_size_check": meta.get("model_size_check"),
            })
        else:
            out["route_level"] = meta.get("route_level")
    except MemoryError:
        out["seconds"] = time.perf_counter() - t0
        out["error"] = "MEMORY_ERROR"
    except Exception as exc:  # the failure is recorded, not hidden (protocol §6)
        out["seconds"] = time.perf_counter() - t0
        out["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    out["maxrss_kib_after"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return out


def check_preflight_arms(edd: Dict[str, Any], spt: Dict[str, Any], warm: Dict[str, Any]) -> None:
    """Raise unless both rules scheduled the route at operation level and CP-SAT applied a complete hint."""
    for rule in (edd, spt):
        if rule.get("status") != "OK" or rule.get("route_level") != "operation":
            raise PreflightError(f"{rule.get('arm')} did not dispatch the route at operation level: {rule.get('error') or rule}")
    info = warm.get("warm_start") or {}
    if warm.get("status") != "OK" or info.get("status") != "APPLIED":
        raise PreflightError(f"warm CP-SAT arm did not apply the warm start: {warm.get('error') or info}")
    if info.get("hinted_variables") != info.get("model_variables"):
        raise PreflightError(f"warm start hint is incomplete: {info}")


def preflight() -> None:
    """Protocol §8: on one development instance (route, calendar, setups) prove all three arms run."""
    from qit_solver.scheduling import parse_scheduling_dict

    problem = parse_scheduling_dict(generate_instance(8, 2, True, 2, True, DEVELOPMENT_SEEDS[0]))
    check_preflight_arms(run_arm(problem, "EDD", 5.0), run_arm(problem, "SPT", 5.0), run_arm(problem, "CP_SAT", 5.0))


def worker_main(spec_json: str, time_limit: float) -> int:
    from qit_solver.scheduling import parse_scheduling_dict

    spec = json.loads(spec_json)
    data = generate_instance(spec["n"], spec["m"], spec["setup"], spec["route"], spec["calendar"], spec["seed"])
    print(json.dumps({"instance_sha256": instance_sha256(data)}), flush=True)
    problem = parse_scheduling_dict(data)
    for arm in ARMS:
        print(json.dumps(run_arm(problem, arm, time_limit)), flush=True)
    return 0


def run_instance(spec: Dict[str, Any], time_limit: float) -> Dict[str, Any]:
    """Run all arms of one instance in a child process under RLIMIT_AS."""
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
        stderr, returncode = "", None
    lines: List[Dict[str, Any]] = []
    for raw in stdout.splitlines():
        try:
            lines.append(json.loads(raw))
        except ValueError:
            continue
    return {"lines": lines, "returncode": returncode, "timed_out": timed_out, "stderr_tail": stderr[-300:]}


def build_record(spec: Dict[str, Any], worker: Dict[str, Any], time_limit: float) -> Dict[str, Any]:
    """One result record from the worker output; an arm the worker never reported is FAILED."""
    shas = {x["instance_sha256"] for x in worker["lines"] if "instance_sha256" in x}
    reported = {x["arm"]: x for x in worker["lines"] if "arm" in x}
    reason = "WORKER_TIMEOUT" if worker["timed_out"] else f"WORKER_EXIT_{worker['returncode']}"
    arms = {arm: reported.get(arm) or {"arm": arm, "status": "FAILED", "error": reason, "seconds": None} for arm in ARMS}
    return {
        **spec,
        "run": "R4",
        "generator_version": GENERATOR_VERSION,
        "instance_sha256": next(iter(shas)) if len(shas) == 1 else None,
        "objective": OBJECTIVE,
        "cp_sat_time_limit": time_limit,
        "cp_sat_workers": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "worker_returncode": worker["returncode"],
        "worker_timed_out": worker["timed_out"],
        "worker_stderr_tail": worker["stderr_tail"] if worker["returncode"] != 0 else "",
        "arms": arms,
    }


def run_campaign(
    specs: Iterable[Dict[str, Any]],
    out_path: Path,
    time_limit: float = CP_SAT_TIME_LIMIT,
    executor: Callable[[Dict[str, Any], float], Dict[str, Any]] = run_instance,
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
            a = record["arms"]
            log(f"[{counts['run'] + counts['skipped_already_done']:3d}] {spec['instance_id']} "
                f"EDD={a['EDD'].get('tardy_jobs_count')} SPT={a['SPT'].get('tardy_jobs_count')} "
                f"WARM={a['CP_SAT'].get('tardy_jobs_count')} ({a['CP_SAT'].get('solver_status') or a['CP_SAT'].get('error')}, "
                f"{a['CP_SAT'].get('solution_source')})")
    return counts


def solver_file_hashes() -> Dict[str, str]:
    return {name: hashlib.sha256((REPO_ROOT / name).read_bytes()).hexdigest() for name in SOLVER_FILES}


def solver_file_hashes_at(commit: str) -> Dict[str, str]:
    """SHA-256 of the solver files as committed in ``commit`` (the #430 code PR's merge commit)."""
    out: Dict[str, str] = {}
    for name in SOLVER_FILES:
        blob = subprocess.run(["git", "-C", str(REPO_ROOT), "show", f"{commit}:{name}"],
                              capture_output=True, check=True).stdout
        out[name] = hashlib.sha256(blob).hexdigest()
    return out


def tracked_tree_clean() -> bool:
    """True when no tracked file differs from HEAD (raw output under reports/ is untracked)."""
    proc = subprocess.run(["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=no"],
                          capture_output=True, text=True, check=True)
    return proc.stdout.strip() == ""


def check_solver_identity(current: Dict[str, str], expected: Dict[str, str], clean: bool) -> None:
    """Protocol §8: the evaluation run tests exactly the solver of the #430 code PR's merge commit."""
    if not clean:
        raise PreflightError("tracked files differ from HEAD; the evaluation run needs a clean tree")
    differing = sorted(name for name in SOLVER_FILES if current.get(name) != expected.get(name))
    if differing:
        raise PreflightError(f"solver files differ from the declared solver commit: {differing}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seeds", choices=("evaluation", "development"), default="evaluation")
    parser.add_argument("--time-limit", type=float, default=CP_SAT_TIME_LIMIT)
    parser.add_argument("--limit", type=int, default=None, help="development only: run the first N specs")
    parser.add_argument("--solver-commit", default=None,
                        help="merge commit of the #430 code PR; required for the evaluation run (protocol §8)")
    parser.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.worker is not None:
        return worker_main(args.worker, args.time_limit)
    if args.out is None:
        parser.error("--out is required")
    if args.seeds == "evaluation" and (args.limit is not None or args.time_limit != CP_SAT_TIME_LIMIT):
        parser.error("the evaluation run is pre-registered: --limit and a different --time-limit are development only")
    if args.seeds == "evaluation" and not args.solver_commit:
        parser.error("the evaluation run needs --solver-commit (merge commit of the #430 code PR)")

    current_hashes = solver_file_hashes()
    clean = tracked_tree_clean()
    try:
        if args.solver_commit:
            check_solver_identity(current_hashes, solver_file_hashes_at(args.solver_commit), clean)
        preflight()
    except PreflightError as exc:
        print(f"PREFLIGHT_FAILED: {exc}", file=sys.stderr)
        return 2

    specs = list(iter_specs(EVALUATION_SEEDS if args.seeds == "evaluation" else DEVELOPMENT_SEEDS))
    if args.limit is not None:
        specs = specs[: args.limit]
    import ortools

    t0 = time.time()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    load_start = os.getloadavg()
    counts = run_campaign(specs, args.out, args.time_limit)
    manifest = {
        "issue": 430,
        "run": "R4",
        "generator_version": GENERATOR_VERSION,
        "seed_set": args.seeds,
        "evaluation_seeds": list(EVALUATION_SEEDS),
        "planned_instances": len(specs),
        "counts_this_invocation": counts,
        "recorded_instances": len(load_done(args.out)),
        "arms": list(ARMS),
        "cp_sat_time_limit": args.time_limit,
        "cp_sat_workers": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "preflight": "PASSED",
        "git_head": _git_head(),
        "solver_file_sha256": current_hashes,
        "solver_commit": args.solver_commit,
        "solver_identity_check": "PASSED" if args.solver_commit else "NOT_REQUESTED",
        "tracked_tree_clean": clean,
        "python": platform.python_version(),
        "ortools": ortools.__version__,
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "kernel": platform.release(),
        "loadavg_at_start": list(load_start),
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
