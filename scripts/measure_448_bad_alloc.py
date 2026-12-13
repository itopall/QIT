"""#448: CP-SAT bellek tavanı × iş parçacığı ölçümü (hazırlık süreli n=100, m=6 örnekleri).

Her ölçüm ayrı bir alt süreçtir: (örnek, RLIMIT_AS, iş parçacığı sayısı, sıcak başlangıç). Alt süreç
yalnız bir CP-SAT kolunu koşar. Sınırsız koşuda (``limit_mib = 0``) ``VmPeak`` (sanal adres tepe) ve
``VmHWM`` (RSS tepe) okunur; sınırlı koşuda çöküş (çıkış kodu) kaydedilir. Bu betik bir ön kayıtlı
deney değildir: R3'ün geliştirme verisi sayılan 21..30 tohumları üzerinde teşhis ölçümüdür.
"""
from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_380_synthetic_instances import generate_instance  # noqa: E402

OBJECTIVE = "min_tardy_jobs"
N, M, SETUP = 100, 6, True
TARDINESS_FACTORS: Tuple[float, ...] = (0.2, 0.4, 0.6)
SEEDS: Tuple[int, ...] = tuple(range(21, 31))
TIME_LIMIT = 10.0
GRACE = 60.0
MIB = 1024 * 1024


def _status_kb(field: str) -> Optional[int]:
    with open("/proc/self/status", encoding="ascii") as handle:
        for line in handle:
            if line.startswith(field + ":"):
                return int(line.split()[1])
    return None


def worker_main(spec_json: str) -> int:
    """Alt süreç: tek CP-SAT kolu; çıktı tek JSON satırı."""
    from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate

    spec = json.loads(spec_json)
    problem = parse_scheduling_dict(generate_instance(N, M, spec["tf"], SETUP, spec["seed"]))
    config: Dict[str, Any] = {"objective": OBJECTIVE, "time_limit": spec["time_limit"], "num_workers": spec["workers"]}
    if not spec["warm"]:
        config["warm_start"] = False
    out: Dict[str, Any] = {"status": "FAILED", "error": None}
    try:
        candidate = solve_scheduling_cp_sat(problem, config)
        report = validate_scheduling_candidate(problem, candidate, OBJECTIVE)
        out["status"] = "OK" if report.validation_status == "VALID" else f"VALIDATION_{report.validation_status}"
        out["tardy_jobs_count"] = report.metrics.get("tardy_jobs_count")
    except MemoryError:
        out["error"] = "MEMORY_ERROR"
    except Exception as exc:  # kayıt altına alınır, saklanmaz
        out["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    out["vm_peak_kb"] = _status_kb("VmPeak")
    out["vm_hwm_kb"] = _status_kb("VmHWM")
    print(json.dumps(out), flush=True)
    return 0


def run_case(spec: Dict[str, Any]) -> Dict[str, Any]:
    limit = int(spec["limit_mib"]) * MIB

    def _limit() -> None:
        if limit:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))

    cmd = [sys.executable, "-E", "-B", str(Path(__file__).resolve()), "--worker", json.dumps(spec)]
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, preexec_fn=_limit)
    try:
        stdout, stderr = proc.communicate(timeout=spec["time_limit"] + GRACE)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        timed_out = True
    record: Dict[str, Any] = dict(spec)
    record.update({"returncode": proc.returncode, "timed_out": timed_out,
                   "seconds": round(time.perf_counter() - t0, 2),
                   "crashed": proc.returncode != 0,
                   "stderr_tail": stderr.strip().splitlines()[-1][:200] if proc.returncode != 0 and stderr.strip() else ""})
    lines = [ln for ln in stdout.splitlines() if ln.startswith("{")]
    if lines:
        record.update(json.loads(lines[-1]))
    return record


def build_specs(limits: List[int], workers: List[int], warms: List[bool], seeds: List[int]) -> List[Dict[str, Any]]:
    specs = []
    for tf in TARDINESS_FACTORS:
        for seed in seeds:
            for limit in limits:
                for w in workers:
                    for warm in warms:
                        specs.append({"tf": tf, "seed": seed, "limit_mib": limit, "workers": w, "warm": warm,
                                      "time_limit": TIME_LIMIT})
    return specs


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--limits", default="0,512,768,1024", help="MiB; 0 = sınırsız")
    parser.add_argument("--workers", default="1,2")
    parser.add_argument("--warm", default="1,0", help="1 = sıcak, 0 = soğuk")
    parser.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    parser.add_argument("--parallel", type=int, default=4)
    args = parser.parse_args(argv)
    if args.worker is not None:
        return worker_main(args.worker)
    if args.out is None:
        parser.error("--out gerekli")
    specs = build_specs([int(x) for x in args.limits.split(",")], [int(x) for x in args.workers.split(",")],
                        [x == "1" for x in args.warm.split(",")], [int(x) for x in args.seeds.split(",")])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = 0
    with args.out.open("w", encoding="utf-8") as handle, ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for record in pool.map(run_case, specs):
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            done += 1
            if done % 20 == 0:
                print(f"{done}/{len(specs)}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
