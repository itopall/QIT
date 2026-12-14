"""#460: CP-SAT boyut koruması (`MODEL_SIZE_LIMIT`) tahmini ile gerçek bellek tepesinin karşılaştırması.

Hücreler: R4 üreticisi (`qit-430-r4-v1`), n=100 (``--n`` ile değişir), hazırlık süreli, rota=2, m ∈ {3, 6},
takvim yok/var.
Tohumlar 41..50: teşhis/ayar verisi. R4 değerlendirme tohumları (31..40) ve önceki 1..40 kullanılmaz.

Her ölçüm ayrı bir alt süreçtir ve yalnız sıcak başlangıçlı CP-SAT kolunu koşar (`min_tardy_jobs`, 10 s):
- ``limit_mib = 0``: `RLIMIT_AS` yok, koruma kendiliğinden devre dışıdır (sınır okunamaz);
- ``limit_mib > 0``: `RLIMIT_AS` uygulanır ve ``--guard off`` ile koruma geçici kapatılır, böylece aramanın
  bu tavanda gerçekten çöküp çökmediği görülür (çöküş = sıfır olmayan çıkış kodu).
Alt süreç modelin değişken sayısını, korumanın o tavan için hesapladığı tahmini, `VmPeak` (sanal adres
tepesi) ve `VmHWM` (RSS tepesi) değerlerini tek JSON satırında yazar. Bu betik ön kayıtlı bir deney
değildir; sonuçları bir iyileşme iddiasını desteklemez. Yalnız sentetik veri.

Kullanım:
    /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B \
        /abs/scripts/measure_460_model_size.py --out /abs/out.jsonl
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
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_430_r4_instances import generate_instance  # noqa: E402

OBJECTIVE = "min_tardy_jobs"
N, SETUP, ROUTE = 100, True, 2
MACHINES = (3, 6)
CALENDARS = (False, True)
SEEDS = tuple(range(41, 51))
FORBIDDEN_SEEDS = frozenset(range(1, 41))  # R4 (31..40) and earlier evaluation/development seeds
TIME_LIMIT = 10.0
GRACE = 240.0
MIB = 1024 * 1024
ESTIMATE_LIMIT_MIB = 1024.0  # the estimate is reported against the production 1 GiB limit


def _status_kb(field: str) -> Optional[int]:
    with open("/proc/self/status", encoding="ascii") as handle:
        for line in handle:
            if line.startswith(field + ":"):
                return int(line.split()[1])
    return None


def worker_main(spec_json: str) -> int:
    """Alt süreç: tek sıcak CP-SAT kolu; çıktı tek JSON satırı."""
    from qit_solver import scheduling
    from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate

    spec = json.loads(spec_json)
    seen: Dict[str, Any] = {}
    original_check = scheduling.cp_sat_model_size_check

    def recording_check(variables: int, calendar: bool, num_workers: int, limit_mib: Optional[float]) -> Dict[str, Any]:
        seen["model_variables"] = variables
        seen["estimate_at_1gib"] = original_check(variables, calendar, num_workers, ESTIMATE_LIMIT_MIB)
        result = original_check(variables, calendar, num_workers, limit_mib)
        if spec["guard"] == "off":
            result = dict(result, exceeds=False)
        return result

    scheduling.cp_sat_model_size_check = recording_check
    problem = parse_scheduling_dict(generate_instance(spec.get("n", N), spec["m"], SETUP, ROUTE, spec["calendar"],
                                                      spec["seed"]))
    seen["shared_machine_pairs"] = scheduling.shared_machine_pair_count(
        [op.eligible(problem.machines) for op in problem.get_operations()])
    config: Dict[str, Any] = {"objective": OBJECTIVE, "time_limit": spec["time_limit"], "num_workers": spec["workers"]}
    out: Dict[str, Any] = {"status": "FAILED", "error": None}
    try:
        candidate = solve_scheduling_cp_sat(problem, config)
        report = validate_scheduling_candidate(problem, candidate, OBJECTIVE)
        out["status"] = "OK" if report.validation_status == "VALID" else f"VALIDATION_{report.validation_status}"
        out["tardy_jobs_count"] = report.metrics.get("tardy_jobs_count")
        meta = candidate.metadata
        out["solution_source"] = meta.get("solution_source")
        out["fallback_reason"] = meta.get("warm_start_fallback_reason")
        out["solver_status"] = meta.get("solver_status")
        out["warm_rule_objective"] = (meta.get("warm_start") or {}).get("objective_value")
        out["worker_count"] = meta.get("worker_count")
        out["model_size_check"] = meta.get("model_size_check")
    except MemoryError:
        out["error"] = "MEMORY_ERROR"
    except Exception as exc:  # kayıt altına alınır, saklanmaz
        out["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    out.update(seen)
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
        stdout, stderr = proc.communicate(timeout=spec["time_limit"] * 2 + GRACE)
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


def build_specs(limits: List[int], workers: List[int], seeds: List[int], machines: List[int],
                calendars: List[bool], guard: str, n: int = N, time_limit: float = TIME_LIMIT) -> List[Dict[str, Any]]:
    bad = sorted(set(seeds) & FORBIDDEN_SEEDS)
    if bad:
        raise ValueError(f"Seeds {bad} are reserved (R4 evaluation 31..40 and earlier 1..40); use 41 or above.")
    return [{"n": n, "m": m, "calendar": cal, "seed": seed, "limit_mib": limit, "workers": w, "guard": guard,
             "time_limit": time_limit}
            for m in machines for cal in calendars for seed in seeds for limit in limits for w in workers]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--limits", default="0,1024", help="MiB; 0 = sınırsız")
    parser.add_argument("--workers", default="1,2")
    parser.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    parser.add_argument("--machines", default=",".join(map(str, MACHINES)))
    parser.add_argument("--calendars", default="0,1")
    parser.add_argument("--guard", choices=("off", "on"), default="off")
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--n", type=int, default=N, help="iş sayısı (rota=2: operasyon sayısı 2n)")
    parser.add_argument("--time-limit", type=float, default=TIME_LIMIT)
    args = parser.parse_args(argv)
    if args.worker is not None:
        return worker_main(args.worker)
    if args.out is None:
        parser.error("--out gerekli")
    specs = build_specs([int(x) for x in args.limits.split(",")], [int(x) for x in args.workers.split(",")],
                        [int(x) for x in args.seeds.split(",")], [int(x) for x in args.machines.split(",")],
                        [x == "1" for x in args.calendars.split(",")], args.guard, args.n, args.time_limit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = 0
    with args.out.open("w", encoding="utf-8") as handle, ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for record in pool.map(run_case, specs):
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            done += 1
            if done % 10 == 0:
                print(f"{done}/{len(specs)}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
