"""#507 realistic synthetic pilot (SP): campaign runner.

Protocol: docs/reports/507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md (§4, §6, §8, §9). One history x arm runs
in its own child process under ``RLIMIT_AS`` 512 MiB (K2). In the QIT arm every CP-SAT solve runs in a
forked grandchild (same address-space cap, ``num_workers = 1``, 10 s wall-clock limit, K1), so an
exception, a memory failure, a crash or a timeout of one solve becomes ``QIT_SOLVE_FAILURE`` and the EDD
plan is applied for that replan (§6) instead of ending the history.

Outputs in ``--out-dir`` (append-only JSONL, fsync'ed):
- ``periods.jsonl``: one line per counted period x arm (§9.2);
- ``replans.jsonl``: one line per replan call (§9.2);
- ``runs.jsonl``: one line per finished history x arm (status, counts, stream SHA-256, ``run_uid``);
  only period and replan lines whose ``run_uid`` is here count, so a run cut off mid-write is re-run on
  resume without double counting;
- ``manifest.jsonl``: one line per invocation (commit, file SHA-256, versions, limits, resume flag).

Start check: forbidden seeds are refused; the evaluation seeds (5101..5148) are refused unless the
protocol is sealed (status line without ``NOT_SEALED``, solver SHA-256 written in it), the work tree is
clean and a K7 approval reference is given. Serialization: the runner holds
``/home/vest/.cache/qit-bench.lock`` (taken here, or held by a ``/usr/bin/flock`` parent).

Synthetic data only: no result of this runner supports a claim about a real company's value.

Usage (smoke):
    /usr/bin/python3 -E -B /abs/scripts/run_507_synthetic_pilot.py --seed-set smoke --out-dir /abs/out
"""

from __future__ import annotations

import argparse
import errno
import fcntl
import hashlib
import json
import os
import pickle
import platform
import re
import resource
import select
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_507_synthetic_pilot import (  # noqa: E402
    EVALUATION_SEEDS,
    FORBIDDEN_SEEDS,
    GENERATOR_VERSION,
    SEED_SETS,
    cell_for_seed,
    generate_history,
    history_id,
    stream_sha256,
)
from scripts.sim_507_rolling_horizon import (  # noqa: E402
    ArmFailure,
    PolicyFailure,
    best_rule_policy,
    edd_policy,
    qit_info,
    simulate,
    spt_policy,
)

ARMS: Tuple[str, ...] = ("EDD", "SPT", "BEST_RULE", "QIT")
CP_SAT_TIME_LIMIT = 10.0  # K1, wall clock
CP_SAT_WORKERS = 1  # K2
RLIMIT_AS_BYTES = 512 * 1024 * 1024  # K2
SOLVE_GRACE_SECONDS = 50.0  # model build and validation on top of the CP-SAT limit, per solve
HISTORY_TIMEOUT_SECONDS = 4 * 3600.0  # one history x arm child; 140 replans x 10 s is about 23 min
LOCK_PATH = Path("/home/vest/.cache/qit-bench.lock")
PROTOCOL_PATH = REPO_ROOT / "docs" / "reports" / "507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md"
SOLVER_FILES: Tuple[str, ...] = ("qit_solver/scheduling.py", "qit_solver/dispatching.py")
# The K7 approval must be a link to the owner's comment; the runner checks its form, not that it is genuine.
K7_APPROVAL_PATTERN = re.compile(r"https://github\.com/itopall/QIT/(issues|pull)/\d+#issuecomment-\d+")
SP_FILES: Tuple[str, ...] = (
    "scripts/gen_507_synthetic_pilot.py", "scripts/sim_507_rolling_horizon.py",
    "scripts/run_507_synthetic_pilot.py", "scripts/analyze_507_synthetic_pilot.py",
)


class StartCheckError(RuntimeError):
    """The pre-registered start check failed; the run does not start (§6)."""


# --- Start check (§3.4, §6, §8.2) -----------------------------------------------------------------


def file_hashes(names: Iterable[str]) -> Dict[str, str]:
    return {n: hashlib.sha256((REPO_ROOT / n).read_bytes()).hexdigest() for n in names}


def protocol_seal_status(text: str, solver_sha: Dict[str, str]) -> Tuple[bool, str]:
    """Sealed iff the status line has no NOT_SEALED and every solver SHA-256 is written in the protocol."""
    status = next((line for line in text.splitlines() if line.startswith("- **Durum:**")), None)
    if status is None:
        return False, "protocol has no '- **Durum:**' status line"
    if "NOT_SEALED" in status or "SEALED" not in status:
        return False, f"protocol is not sealed: {status.strip()[:120]}"
    missing = [n for n, h in solver_sha.items() if h not in text]
    if missing:
        return False, f"solver SHA-256 of {missing} not written in the sealed protocol"
    return True, "SEALED"


def git_state() -> Dict[str, Any]:
    def run(*args: str) -> Optional[str]:
        try:
            return subprocess.run(["/usr/bin/git", "-C", str(REPO_ROOT), *args], capture_output=True,
                                  text=True, check=True).stdout.strip()
        except Exception:
            return None

    status = run("status", "--porcelain", "--untracked-files=no")
    return {"head": run("rev-parse", "HEAD"), "dirty": None if status is None else bool(status)}


def start_check(seed_set: str, seeds: List[int], *, protocol_text: Optional[str], k7_approval: Optional[str],
                git: Dict[str, Any], solver_sha: Dict[str, str]) -> Dict[str, Any]:
    """Raise ``StartCheckError`` unless this seed set may run now; return what was checked."""
    if seed_set not in SEED_SETS:
        raise StartCheckError(f"unknown seed set {seed_set!r}")
    bad = sorted(set(seeds) & FORBIDDEN_SEEDS)
    if bad:
        raise StartCheckError(f"forbidden seeds (other studies, §3.4): {bad}")
    stray = sorted(set(seeds) - set(SEED_SETS[seed_set]))
    if stray:
        raise StartCheckError(f"seeds {stray} are not in the {seed_set} set")
    evaluation = sorted(set(seeds) & set(EVALUATION_SEEDS))
    if seed_set != "evaluation" and evaluation:
        raise StartCheckError(f"evaluation seeds outside the evaluation set: {evaluation}")
    checked: Dict[str, Any] = {"seed_set": seed_set, "seal": "NOT_REQUIRED"}
    if seed_set == "evaluation":
        if protocol_text is None:
            raise StartCheckError("evaluation seeds need the sealed protocol; protocol not found")
        sealed, why = protocol_seal_status(protocol_text, solver_sha)
        if not sealed:
            raise StartCheckError(f"evaluation seeds 5101..5148 refused before the seal: {why}")
        if git.get("dirty") is not False:
            raise StartCheckError("evaluation run needs a clean work tree at a known commit")
        if not k7_approval:
            raise StartCheckError("evaluation run needs --k7-approval (a link to the owner's K7 approval)")
        if not K7_APPROVAL_PATTERN.fullmatch(k7_approval):
            raise StartCheckError("--k7-approval must be a link of the form "
                                  "https://github.com/itopall/QIT/(issues|pull)/<n>#issuecomment-<id> "
                                  f"(the owner's K7 approval); got {k7_approval[:80]!r}")
        checked.update({"seal": "SEALED", "k7_approval": k7_approval})
    return checked


# --- Bench lock (§4 "Süreç yalıtımı") -------------------------------------------------------------


def _parent_holds_lock(lock_path: Path) -> bool:
    try:
        raw = Path(f"/proc/{os.getppid()}/cmdline").read_bytes()
    except OSError:
        return False
    argv = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
    return bool(argv) and os.path.basename(argv[0]) == "flock" and str(lock_path) in argv


def acquire_bench_lock(lock_path: Path = LOCK_PATH) -> Tuple[Optional[int], str]:
    """Hold the bench lock: taken here (non-blocking), or already held by a ``/usr/bin/flock`` parent."""
    if _parent_holds_lock(lock_path):
        return None, "HELD_BY_PARENT_FLOCK"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        if exc.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
            raise StartCheckError(f"bench lock {lock_path} is held by another run")
        raise
    return fd, "TAKEN"


# --- Isolated QIT solve (§6 QIT_SOLVE_FAILURE) ----------------------------------------------------


def _limit_address_space() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (RLIMIT_AS_BYTES, RLIMIT_AS_BYTES))


def run_in_fork(fn: Callable[[], Any], timeout: float) -> Tuple[Any, float]:
    """Run ``fn`` in a forked child; return (result, child peak RSS MiB) or raise ``PolicyFailure``."""
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:  # child
        os.close(read_fd)
        code = 0
        try:
            try:
                payload = {"ok": True, "result": fn()}
            except MemoryError:
                payload = {"ok": False, "reason": "MEMORY_ERROR"}
            except BaseException as exc:  # noqa: BLE001 - reported to the parent
                payload = {"ok": False, "reason": f"{type(exc).__name__}: {str(exc)[:300]}"}
            payload["peak_rss_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
            data = pickle.dumps(payload)
            view = memoryview(data)
            while view:
                view = view[os.write(write_fd, view):]
        except BaseException:  # noqa: BLE001
            code = 3
        finally:
            os._exit(code)
    os.close(write_fd)
    chunks: List[bytes] = []
    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                timed_out = True
                break
            ready, _, _ = select.select([read_fd], [], [], left)
            if not ready:
                continue
            chunk = os.read(read_fd, 1 << 16)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        os.close(read_fd)
    if timed_out:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    _, status = os.waitpid(pid, 0)
    if timed_out:
        raise PolicyFailure("SUBPROCESS_TIMEOUT")
    try:
        payload = pickle.loads(b"".join(chunks))
    except Exception:
        raise PolicyFailure(f"SUBPROCESS_EXIT_{os.waitstatus_to_exitcode(status)}")
    if not payload.get("ok"):
        raise PolicyFailure(payload.get("reason", "UNKNOWN"), {"peak_rss_mib": payload.get("peak_rss_mib")})
    return payload["result"], payload.get("peak_rss_mib")


def make_isolated_qit_policy(time_limit: float = CP_SAT_TIME_LIMIT, num_workers: int = CP_SAT_WORKERS,
                             grace: float = SOLVE_GRACE_SECONDS):
    def policy(problem: Any) -> Tuple[Any, Dict[str, Any]]:
        def solve() -> Any:
            from qit_solver.scheduling import solve_scheduling_cp_sat

            return solve_scheduling_cp_sat(problem, {"objective": "min_tardy_jobs", "time_limit": float(time_limit),
                                                     "num_workers": int(num_workers)})

        candidate, rss = run_in_fork(solve, time_limit + grace)
        return candidate, {**qit_info(candidate), "peak_rss_mib": rss}

    return policy


def _rss_policy(policy):
    def wrapped(problem: Any) -> Tuple[Any, Dict[str, Any]]:
        candidate, info = policy(problem)
        return candidate, {**info, "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0}

    return wrapped


ARM_POLICIES = {"EDD": edd_policy, "SPT": spt_policy, "BEST_RULE": best_rule_policy}


# --- Child: one history x arm ---------------------------------------------------------------------


def child_main(spec: Dict[str, Any]) -> int:
    """Simulate one history x arm and print JSON lines: periods, replans, then one summary line."""
    cell = cell_for_seed(spec["seed"])
    stream = generate_history(cell, spec["seed"], periods=spec.get("periods", 10))
    arm = spec["arm"]
    if arm == "QIT":
        policy, fallback = make_isolated_qit_policy(spec["time_limit"]), _rss_policy(edd_policy)
    else:
        policy, fallback = _rss_policy(ARM_POLICIES[arm]), None
    summary: Dict[str, Any] = {"kind": "summary", "stream_sha256": stream_sha256(stream),
                               "jobs": len(stream.jobs), "breakdowns": len(stream.breakdowns)}
    try:
        hist = simulate(stream, policy, periods=spec.get("periods", 10), warmup=spec.get("warmup", 2),
                        arm=arm, fallback=fallback)
    except ArmFailure as exc:
        summary.update({"status": "ARM_FAILURE", "error": str(exc)[:500]})
        print(json.dumps(summary, sort_keys=True), flush=True)
        return 0
    for rec in hist.period_records:
        print(json.dumps({"kind": "period", **rec}, sort_keys=True), flush=True)
    for rec in hist.replans:
        print(json.dumps({"kind": "replan", **rec}, sort_keys=True), flush=True)
    summary.update({"status": "OK", "counts": hist.counts, "realized_jobs": len(hist.realized)})
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


def run_child(spec: Dict[str, Any], timeout: float = HISTORY_TIMEOUT_SECONDS) -> Dict[str, Any]:
    cmd = [sys.executable, "-E", "-B", str(Path(__file__).resolve()), "--child", json.dumps(spec)]
    timed_out = False
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, preexec_fn=_limit_address_space,
                              timeout=timeout, cwd=str(REPO_ROOT))
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "", None
    lines = []
    for raw in stdout.splitlines():
        try:
            lines.append(json.loads(raw))
        except ValueError:
            continue
    return {"lines": lines, "returncode": code, "timed_out": timed_out, "stderr_tail": (stderr or "")[-500:]}


# --- Campaign -------------------------------------------------------------------------------------


def _append(handle, record: Dict[str, Any]) -> None:
    handle.write(json.dumps(record, sort_keys=True) + "\n")


def load_done(runs_path: Path) -> Dict[Tuple[str, str], Dict[str, Any]]:
    done: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if runs_path.exists():
        for line in runs_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done[(rec["history_id"], rec["arm"])] = rec
    return done


def iter_specs(seeds: Iterable[int], arms: Iterable[str], time_limit: float, periods: int = 10,
               warmup: int = 2) -> List[Dict[str, Any]]:
    specs = []
    for seed in seeds:
        cell = cell_for_seed(seed)
        for arm in arms:
            specs.append({"history_id": history_id(cell, seed), "seed": seed, "arm": arm,
                          "time_limit": time_limit, "periods": periods, "warmup": warmup})
    return specs


def run_campaign(specs: List[Dict[str, Any]], out_dir: Path,
                 executor: Callable[[Dict[str, Any]], Dict[str, Any]] = run_child,
                 log: Callable[[str], None] = print) -> Dict[str, int]:
    """Run every spec not yet in ``runs.jsonl``. Recorded runs, failures included, are never re-run (§6)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    runs_path = out_dir / "runs.jsonl"
    done = load_done(runs_path)
    counts = {"skipped_already_done": 0, "run": 0}
    paths = {k: out_dir / f"{k}s.jsonl" for k in ("period", "replan")}
    for spec in specs:
        key = (spec["history_id"], spec["arm"])
        if key in done:
            counts["skipped_already_done"] += 1
            continue
        run_uid = uuid.uuid4().hex
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        load1 = os.getloadavg()[0]
        t = time.time()
        result = executor(spec)
        elapsed = round(time.time() - t, 2)
        summary = next((x for x in result["lines"] if x.get("kind") == "summary"), None)
        if result["timed_out"]:
            status = "CHILD_TIMEOUT"
        elif summary is None:
            status = f"CHILD_EXIT_{result['returncode']}"
        else:
            status = summary["status"]
        for kind in ("period", "replan"):
            with paths[kind].open("a", encoding="utf-8") as handle:
                for rec in result["lines"]:
                    if rec.get("kind") == kind and status == "OK":
                        _append(handle, {**{k: v for k, v in rec.items() if k != "kind"}, "run_uid": run_uid})
                handle.flush()
                os.fsync(handle.fileno())
        run_record = {
            **{k: spec[k] for k in ("history_id", "seed", "arm", "time_limit", "periods", "warmup")},
            "run_uid": run_uid, "status": status, "started_utc": started, "elapsed_seconds": elapsed,
            "loadavg_1m_before": load1, "returncode": result["returncode"], "timed_out": result["timed_out"],
            "stderr_tail": result["stderr_tail"] if status != "OK" else "",
            "stream_sha256": (summary or {}).get("stream_sha256"), "counts": (summary or {}).get("counts"),
            "error": (summary or {}).get("error"), "generator_version": GENERATOR_VERSION,
        }
        with runs_path.open("a", encoding="utf-8") as handle:
            _append(handle, run_record)
            handle.flush()
            os.fsync(handle.fileno())
        done[key] = run_record
        counts["run"] += 1
        log(f"[{counts['run'] + counts['skipped_already_done']:3d}/{len(specs)}] {key[0]} {key[1]} {status} "
            f"{elapsed}s {(summary or {}).get('counts')}")
    return counts


def _cpu_model() -> Optional[str]:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--seed-set", choices=tuple(SEED_SETS), default=None)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--seeds", default=None, help="comma-separated subset of the seed set (smoke only)")
    parser.add_argument("--time-limit", type=float, default=CP_SAT_TIME_LIMIT)
    parser.add_argument("--periods", type=int, default=10, help="smoke only")
    parser.add_argument("--warmup", type=int, default=2, help="smoke only")
    parser.add_argument("--k7-approval", default=None, help="link to the owner's K7 approval (evaluation only)")
    parser.add_argument("--protocol", type=Path, default=PROTOCOL_PATH)
    parser.add_argument("--child", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child is not None:
        return child_main(json.loads(args.child))
    if args.seed_set is None or args.out_dir is None:
        parser.error("--seed-set and --out-dir are required")
    arms = [a for a in args.arms.split(",") if a]
    if set(arms) - set(ARMS):
        parser.error(f"unknown arms: {sorted(set(arms) - set(ARMS))}")
    seeds = [int(s) for s in args.seeds.split(",")] if args.seeds else list(SEED_SETS[args.seed_set])
    preregistered = (args.time_limit, args.periods, args.warmup, arms, seeds) == (
        CP_SAT_TIME_LIMIT, 10, 2, list(ARMS), list(SEED_SETS[args.seed_set]))
    if args.seed_set != "smoke" and not preregistered:
        parser.error("calibration and evaluation runs are pre-registered: arms, seeds, time limit and "
                     "periods are fixed (§3, §4); changes are smoke only")

    solver_sha = file_hashes(SOLVER_FILES)
    git = git_state()
    protocol_text = args.protocol.read_text(encoding="utf-8") if args.protocol.exists() else None
    try:
        checked = start_check(args.seed_set, seeds, protocol_text=protocol_text, k7_approval=args.k7_approval,
                              git=git, solver_sha=solver_sha)
        lock_fd, lock_mode = acquire_bench_lock()
    except StartCheckError as exc:
        print(f"START_CHECK_FAILED: {exc}", file=sys.stderr)
        return 2

    import ortools

    specs = iter_specs(seeds, arms, args.time_limit, args.periods, args.warmup)
    resumed = bool(load_done(args.out_dir / "runs.jsonl"))
    t0 = time.time()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    load_start = os.getloadavg()
    counts = run_campaign(specs, args.out_dir)
    manifest = {
        "issue": 507, "study": "SP", "generator_version": GENERATOR_VERSION, "seed_set": args.seed_set,
        "seeds": seeds, "arms": arms, "planned_runs": len(specs), "counts_this_invocation": counts,
        "resumed": resumed, "recorded_runs": len(load_done(args.out_dir / "runs.jsonl")),
        "cp_sat_time_limit": args.time_limit, "cp_sat_workers": CP_SAT_WORKERS,
        "rlimit_as_bytes": RLIMIT_AS_BYTES, "solve_grace_seconds": SOLVE_GRACE_SECONDS,
        "periods": args.periods, "warmup": args.warmup, "start_check": checked, "bench_lock": lock_mode,
        "git_head": git["head"], "git_dirty": git["dirty"], "solver_file_sha256": solver_sha,
        "sp_file_sha256": file_hashes(SP_FILES),
        "protocol_sha256": hashlib.sha256(protocol_text.encode("utf-8")).hexdigest() if protocol_text else None,
        "python": platform.python_version(), "ortools": ortools.__version__, "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(), "kernel": platform.release(), "loadavg_at_start": list(load_start),
        "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    with (args.out_dir / "manifest.jsonl").open("a", encoding="utf-8") as handle:
        _append(handle, manifest)
    if lock_fd is not None:
        os.close(lock_fd)
    print(json.dumps(manifest, sort_keys=True, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
