"""#460 pre-registered run: does CP-SAT now search in R4's MODEL_SIZE_LIMIT cells, and what changes?

Pre-registration: docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md (seal: 460_ROUTE_SETUP_SEARCH_SEAL.json).
Population: the four R4 cells whose 40 instances all fell back to the EDD/SPT plan (PR #458):
generator ``qit-430-r4-v1``, n=100, setup times, route=2, m in {3, 6}, without and with calendars,
tightness 0.4. Evaluation seeds 51..90 (40 per cell, 160 instances). Seeds 1..40 belong to R1-R4 and
seeds 41..50 tuned the #460/#475 size guard; this runner refuses them for the evaluation run.

One instance runs in one child process under a 1 GiB ``RLIMIT_AS`` (#451), arms in the order EDD, SPT,
warm CP-SAT (``min_tardy_jobs``, 30 s, 2 workers requested). The arm calls are the R4 runner's
(``scripts/run_430_r4_calendar_routes.run_arm``, unchanged). After the arms the child reports its
``VmPeak``/``VmHWM`` so the size guard's estimate can be compared with the measured peak.

The evaluation run refuses to start (protocol §8) unless the tracked tree is clean, ``qit_solver/`` is
byte-identical to the declared solver commit, every evaluation instance hashes to the value frozen in
the seal file, and the R4 preflight passes on a development instance.

Synthetic data only: no result of this runner supports a claim about a real company's value.

Usage (evaluation, only after the protocol PR is merged and the run is approved):
    /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B \
        /abs/scripts/run_460_route_setup_search.py --solver-commit 4d060e5da57ec687df8799a79118248385d6e24e \
        --out /abs/reports/460_route_setup_search/results.jsonl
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
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_430_r4_instances import (  # noqa: E402
    GENERATOR_VERSION,
    TIGHTNESS,
    cell_id,
    generate_instance,
    instance_sha256,
)
from scripts.run_380_synthetic_on_time import _cpu_model, _git_head, load_done  # noqa: E402
import scripts.run_430_r4_calendar_routes as r4  # noqa: E402

RUN = "460-route-setup-search"
ISSUE = 460
N_JOBS = 100
MACHINE_COUNTS: Tuple[int, ...] = (3, 6)
CALENDAR_LEVELS: Tuple[bool, ...] = (False, True)
SETUP = True
ROUTE = 2
EVALUATION_SEEDS: Tuple[int, ...] = tuple(range(51, 91))
# 1..40: R1-R4 evaluation seeds (and R4's development grid ran on 9101..9103); 41..50: #460/#475 tuning.
FORBIDDEN_SEEDS = frozenset(range(1, 51))
DEVELOPMENT_SEEDS: Tuple[int, ...] = tuple(range(41, 51))  # tuning seeds: smoke runs only, never counted
OBJECTIVE = "min_tardy_jobs"
CP_SAT_TIME_LIMIT = 30.0  # production default (qit_solver.constants.DEFAULT_CP_SAT_TIME_LIMIT)
CP_SAT_WORKERS = 2  # requested; the #460/#475 guard may run one worker and records worker_downgrade
RLIMIT_AS_BYTES = 1024 * 1024 * 1024  # #451 production default; DEC-0035 unchanged
WORKER_GRACE_SECONDS = 90.0
ARMS: Tuple[str, ...] = ("EDD", "SPT", "CP_SAT")
SOLVER_DIR = "qit_solver"
SOLVER_FILES: Tuple[str, ...] = ("qit_solver/scheduling.py", "qit_solver/dispatching.py", "qit_solver/constants.py")
SEAL_PATH = REPO_ROOT / "docs" / "reports" / "460_ROUTE_SETUP_SEARCH_SEAL.json"
SEALED_FILES: Tuple[str, ...] = (
    "docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md",
    "scripts/run_460_route_setup_search.py",
    "scripts/analyze_460_route_setup_search.py",
    "scripts/gen_430_r4_instances.py",
    "scripts/gen_380_synthetic_instances.py",
    "scripts/run_430_r4_calendar_routes.py",
    # Imported helpers that decide H2 (stratified_bootstrap_ci), load records and resume runs (#479 B2).
    "scripts/analyze_380_synthetic_on_time.py",
    "scripts/run_380_synthetic_on_time.py",
)
BENCH_LOCK = Path("/home/vest/.cache/qit-bench.lock")


class PreflightError(RuntimeError):
    """The evaluation run must not start."""


def bench_lock_held(path: Path = BENCH_LOCK) -> bool:
    """True when the benchmark lock is held by another open file description.

    The documented command takes the lock with ``/usr/bin/flock`` before this process starts, so a
    non-blocking attempt on a fresh descriptor fails while the wrapper holds it. The check cannot tell
    the wrapper from another measurement holding the lock; it records the state and warns when free.
    """
    import fcntl

    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def _limit_address_space() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (RLIMIT_AS_BYTES, RLIMIT_AS_BYTES))


def iter_specs(seeds: Tuple[int, ...] = EVALUATION_SEEDS) -> Iterator[Dict[str, Any]]:
    """The four cells in a fixed order (m, calendar, seed); each spec identifies one instance."""
    for m in MACHINE_COUNTS:
        for calendar in CALENDAR_LEVELS:
            cell = cell_id(N_JOBS, m, SETUP, ROUTE, calendar)
            for k in seeds:
                yield {"n": N_JOBS, "m": m, "setup": SETUP, "route": ROUTE, "calendar": calendar,
                       "seed": k, "cell": cell, "instance_id": f"{cell}|seed={k}"}


def check_seeds(seeds: Iterable[int]) -> None:
    bad = sorted(set(seeds) & FORBIDDEN_SEEDS)
    if bad:
        raise PreflightError(f"seeds {bad} are reserved (1..40 R1-R4, 41..50 #460/#475 tuning)")


def instance_hashes(seeds: Tuple[int, ...] = EVALUATION_SEEDS) -> Dict[str, str]:
    """SHA-256 of every evaluation instance (generation only; nothing is solved)."""
    return {s["instance_id"]: instance_sha256(generate_instance(s["n"], s["m"], s["setup"], s["route"],
                                                                s["calendar"], s["seed"]))
            for s in iter_specs(seeds)}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sealed_file_hashes() -> Dict[str, str]:
    return {name: _sha256_bytes((REPO_ROOT / name).read_bytes()) for name in SEALED_FILES}


def solver_file_hashes() -> Dict[str, str]:
    return {name: _sha256_bytes((REPO_ROOT / name).read_bytes()) for name in SOLVER_FILES}


def seal_payload(solver_commit: str) -> Dict[str, Any]:
    """Content of the seal file: what the evaluation run is bound to."""
    return {
        "issue": ISSUE,
        "run": RUN,
        "generator_version": GENERATOR_VERSION,
        "cells": sorted({s["cell"] for s in iter_specs()}),
        "evaluation_seeds": [EVALUATION_SEEDS[0], EVALUATION_SEEDS[-1]],
        "objective": OBJECTIVE,
        "cp_sat_time_limit": CP_SAT_TIME_LIMIT,
        "cp_sat_workers_requested": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "solver_commit": solver_commit,
        "solver_file_sha256": solver_file_hashes(),
        "sealed_file_sha256": sealed_file_hashes(),
        "instance_sha256": instance_hashes(),
    }


def load_seal(path: Path = SEAL_PATH) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _proc_status_kib(field: str) -> Optional[int]:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def worker_main(spec_json: str, time_limit: float) -> int:
    from qit_solver.scheduling import parse_scheduling_dict

    spec = json.loads(spec_json)
    data = generate_instance(spec["n"], spec["m"], spec["setup"], spec["route"], spec["calendar"], spec["seed"])
    print(json.dumps({"instance_sha256": instance_sha256(data)}), flush=True)
    problem = parse_scheduling_dict(data)
    for arm in ARMS:
        print(json.dumps(r4.run_arm(problem, arm, time_limit)), flush=True)
    print(json.dumps({"proc": {"vm_peak_kib": _proc_status_kib("VmPeak"),
                               "vm_hwm_kib": _proc_status_kib("VmHWM")}}), flush=True)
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
    procs = [x["proc"] for x in worker["lines"] if "proc" in x]
    reason = "WORKER_TIMEOUT" if worker["timed_out"] else f"WORKER_EXIT_{worker['returncode']}"
    arms = {arm: reported.get(arm) or {"arm": arm, "status": "FAILED", "error": reason, "seconds": None} for arm in ARMS}
    return {
        **spec,
        "run": RUN,
        "generator_version": GENERATOR_VERSION,
        "tightness": TIGHTNESS,
        "instance_sha256": next(iter(shas)) if len(shas) == 1 else None,
        "objective": OBJECTIVE,
        "cp_sat_time_limit": time_limit,
        "cp_sat_workers_requested": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "worker_returncode": worker["returncode"],
        "worker_timed_out": worker["timed_out"],
        "worker_stderr_tail": worker["stderr_tail"] if worker["returncode"] != 0 else "",
        "proc": procs[-1] if procs else None,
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
                f"CP_SAT={a['CP_SAT'].get('tardy_jobs_count')} ({a['CP_SAT'].get('solution_source')}, "
                f"{a['CP_SAT'].get('warm_start_fallback_reason') or a['CP_SAT'].get('error') or '-'})")
    return counts


def tracked_tree_clean() -> bool:
    """True when no tracked file differs from HEAD (raw output under reports/ is untracked)."""
    proc = subprocess.run(["/usr/bin/git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=no"],
                          capture_output=True, text=True, check=True)
    return proc.stdout.strip() == ""


def solver_matches_commit(commit: str) -> bool:
    """True when the working tree's ``qit_solver/`` is byte-identical to ``commit``."""
    proc = subprocess.run(["/usr/bin/git", "-C", str(REPO_ROOT), "diff", "--quiet", commit, "--", SOLVER_DIR],
                          capture_output=True)
    if proc.returncode not in (0, 1):
        raise PreflightError(f"git diff against {commit} failed: {proc.stderr.decode()[-200:]}")
    return proc.returncode == 0


def check_evaluation_preflight(seal: Dict[str, Any], solver_commit: str, clean: bool, solver_identical: bool,
                               current_instances: Dict[str, str], current_sealed_files: Dict[str, str]) -> None:
    """Protocol §8: refuse the evaluation run unless it runs exactly what the seal names."""
    if not clean:
        raise PreflightError("tracked files differ from HEAD; the evaluation run needs a clean tree")
    if solver_commit != seal.get("solver_commit"):
        raise PreflightError(f"--solver-commit {solver_commit} is not the sealed solver commit {seal.get('solver_commit')}")
    if not solver_identical:
        raise PreflightError(f"{SOLVER_DIR}/ differs from the sealed solver commit {solver_commit}")
    differing = sorted(k for k in set(seal.get("sealed_file_sha256", {})) | set(current_sealed_files)
                       if seal.get("sealed_file_sha256", {}).get(k) != current_sealed_files.get(k))
    if differing:
        raise PreflightError(f"protocol, runner, analysis or generator differ from the seal: {differing}")
    if current_instances != seal.get("instance_sha256"):
        raise PreflightError("evaluation instances do not hash to the sealed values")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seeds", choices=("evaluation", "development"), default="evaluation")
    parser.add_argument("--time-limit", type=float, default=CP_SAT_TIME_LIMIT)
    parser.add_argument("--limit", type=int, default=None, help="development only: run the first N specs")
    parser.add_argument("--solver-commit", default=None, help="sealed solver commit; required for the evaluation run")
    parser.add_argument("--preflight-only", action="store_true",
                        help="run every evaluation preflight check, solve nothing but the development instance")
    parser.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.worker is not None:
        return worker_main(args.worker, args.time_limit)
    evaluation = args.seeds == "evaluation"
    if evaluation and (args.limit is not None or args.time_limit != CP_SAT_TIME_LIMIT):
        parser.error("the evaluation run is pre-registered: --limit and a different --time-limit are development only")
    if evaluation and not args.solver_commit:
        parser.error("the evaluation run needs --solver-commit (the sealed solver commit)")
    if args.out is None and not args.preflight_only:
        parser.error("--out is required")

    seeds = EVALUATION_SEEDS if evaluation else DEVELOPMENT_SEEDS
    clean = tracked_tree_clean()
    try:
        if evaluation:
            check_seeds(seeds)
            check_evaluation_preflight(load_seal(), args.solver_commit, clean,
                                       solver_matches_commit(args.solver_commit), instance_hashes(),
                                       sealed_file_hashes())
        r4.preflight()
    except PreflightError as exc:
        print(f"PREFLIGHT_FAILED: {exc}", file=sys.stderr)
        return 2
    except r4.PreflightError as exc:
        print(f"PREFLIGHT_FAILED: {exc}", file=sys.stderr)
        return 2
    lock_held = bench_lock_held()
    if not lock_held:
        print(f"WARNING: {BENCH_LOCK} is not held; run under /usr/bin/flock (protocol §4, §8)", file=sys.stderr)
    if args.preflight_only:
        print("PREFLIGHT_PASSED")
        return 0
    assert args.out is not None

    specs = list(iter_specs(seeds))
    if args.limit is not None:
        specs = specs[: args.limit]
    import ortools

    t0 = time.time()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    load_start = os.getloadavg()
    counts = run_campaign(specs, args.out, args.time_limit)
    manifest = {
        "issue": ISSUE,
        "run": RUN,
        "generator_version": GENERATOR_VERSION,
        "seed_set": args.seeds,
        "seeds": [seeds[0], seeds[-1]],
        "planned_instances": len(specs),
        "counts_this_invocation": counts,
        "recorded_instances": len(load_done(args.out)),
        "arms": list(ARMS),
        "objective": OBJECTIVE,
        "cp_sat_time_limit": args.time_limit,
        "cp_sat_workers_requested": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES,
        "preflight": "PASSED",
        "git_head": _git_head(),
        "solver_commit": args.solver_commit,
        "solver_identity_check": "PASSED" if evaluation else "NOT_REQUESTED",
        "solver_file_sha256": solver_file_hashes(),
        "seal_file_sha256": _sha256_bytes(SEAL_PATH.read_bytes()) if SEAL_PATH.exists() else None,
        "tracked_tree_clean": clean,
        "bench_lock": str(BENCH_LOCK),
        "bench_lock_held_at_start": lock_held,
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
