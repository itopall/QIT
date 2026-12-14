"""#460 teşhisi: süre sınırı ve CP-SAT presolve parametrelerinin rota=2 + hazırlık modellerine etkisi.

R4 üreticisi, n=100, hazırlık, rota=2, m ∈ {3, 6}, takvim yok/var; tohumlar 41..50 (ayar verisi).
Boyut koruması kapatılır (``exceeds=False``); her örnek ayrı alt süreçte, isteğe bağlı `RLIMIT_AS` ile koşar.
Yalnız teşhis içindir: sonuçlar bir iyileşme iddiasını desteklemez. Yalnız sentetik veri.

Kullanım (yapılandırma JSON, çıktı JSONL; satırlar eklenir):
    /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B /abs/scripts/probe_460_cp_sat_params.py \
        '{"tag":"t10_probe0","tl":10,"w":1,"limit":1024,"params":{"cp_model_probing_level":0,"symmetry_level":0},
          "seeds":[41,42,43,44,45,46,47,48,49,50]}' /abs/out.jsonl
"""
import json, sys, resource, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
WT = str(Path(__file__).resolve().parents[1])
FORBIDDEN_SEEDS = frozenset(range(1, 41))
def status_kb(f):
    for line in open("/proc/self/status"):
        if line.startswith(f + ":"):
            return int(line.split()[1])
def worker(spec):
    sys.path.insert(0, WT)
    from qit_solver import _cp_sat_lite as cp_model, scheduling
    from scripts.gen_430_r4_instances import generate_instance
    orig = cp_model.CpSolver
    class P(orig):
        def __init__(self):
            super().__init__()
            for k, v in spec["params"].items():
                setattr(self.parameters, k, v)
    cp_model.CpSolver = P
    oc = scheduling.cp_sat_model_size_check
    scheduling.cp_sat_model_size_check = lambda *a: dict(oc(*a), exceeds=False)
    p = scheduling.parse_scheduling_dict(generate_instance(100, spec["m"], True, 2, spec["cal"], spec["seed"]))
    t0 = time.perf_counter()
    c = scheduling.solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": spec["tl"], "num_workers": spec["w"]})
    rep = scheduling.validate_scheduling_candidate(p, c, "min_tardy_jobs")
    md = c.metadata
    print(json.dumps({"src": md.get("solution_source"), "tardy": rep.metrics.get("tardy_jobs_count"), "valid": rep.validation_status,
                      "hint": (md.get("warm_start") or {}).get("objective_value"), "secs": round(time.perf_counter()-t0, 1),
                      "peak": status_kb("VmPeak")//1024, "hwm": status_kb("VmHWM")//1024}))
def run(spec):
    lim = spec["limit"] * 1024 * 1024
    pre = (lambda: resource.setrlimit(resource.RLIMIT_AS, (lim, lim))) if lim else None
    pr = subprocess.run([sys.executable, "-E", "-B", __file__, "--worker", json.dumps(spec)], capture_output=True, text=True, preexec_fn=pre, timeout=600)
    out = dict(spec, rc=pr.returncode)
    ls = [l for l in pr.stdout.splitlines() if l.startswith("{")]
    if ls: out.update(json.loads(ls[-1]))
    elif pr.returncode: out["err"] = (pr.stderr.strip().splitlines() or [""])[-1][:120]
    return out
if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(json.loads(sys.argv[2])); sys.exit(0)
    cfg = json.loads(sys.argv[1]); outp = sys.argv[2]
    if set(cfg["seeds"]) & FORBIDDEN_SEEDS:
        raise SystemExit("seeds 1..40 are reserved (R4 evaluation 31..40 and earlier); use 41 or above")
    specs = [dict(m=m, cal=cal, seed=s, tl=cfg["tl"], w=cfg["w"], limit=cfg.get("limit", 0), params=cfg["params"], tag=cfg.get("tag", ""))
             for m in cfg.get("machines", [3, 6]) for cal in cfg.get("cals", [False, True]) for s in cfg["seeds"]]
    with open(outp, "a") as fh, ThreadPoolExecutor(cfg.get("par", 2)) as pool:
        for r in pool.map(run, specs):
            fh.write(json.dumps(r) + "\n"); fh.flush()
