#!/usr/bin/env python3
"""Issue #25/#94 bounded RLIMIT_AS probe of `python -m qit_solver.http_worker`.

Usage: scripts/probe_issue25_rlimit.py <repo_root> <limit_mib[,limit_mib...]> <hang_seconds>

Mirrors the http_execution worker env (OPENBLAS_NUM_THREADS=1 ...), sends the
tests/test_task20_execution.py payload, and kills the session after <hang_seconds>,
recording /proc State/Threads/VmSize/VmRSS/CPU of a still-running worker. One JSON
line per limit; paths under <repo_root> are redacted. Extra env (QIT_ENV_PAD*) is
inherited, which is how the historical 128 MiB drift was reproduced.
"""
import json, os, resource, subprocess, sys, time
root, limits, hang_s = sys.argv[1], [int(x) for x in sys.argv[2].split(",")], float(sys.argv[3])
threads = os.environ.get("PROBE_BLAS_THREADS", "1")
sys.path.insert(0, root)
import importlib.util as _u
_spec=_u.spec_from_file_location('t20', os.path.join(root,'tests','test_task20_execution.py')); _m=_u.module_from_spec(_spec); _spec.loader.exec_module(_m); problem=_m.problem  # same payload as historical test
req = json.dumps({"kind": "solve", "problem": problem(), "solver": "auto", "operation": None,
                  "quantum": None, "cp_sat": None, "evidence": False}).encode()
env = dict(os.environ, PYTHONPATH=root, OPENBLAS_NUM_THREADS=threads, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
           NUMEXPR_NUM_THREADS="1", RAYON_NUM_THREADS="1", MALLOC_ARENA_MAX="2")
def status(pid):
    try:
        d = dict(l.split(":", 1) for l in open(f"/proc/{pid}/status").read().splitlines() if ":" in l)
        st = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        tck = os.sysconf("SC_CLK_TCK")
        return {"state": d["State"].split()[0], "threads": int(d["Threads"]), "vm_size_kb": int(d["VmSize"].split()[0]),
                "vm_rss_kb": int(d["VmRSS"].split()[0]), "cpu_s": round((int(st[11]) + int(st[12])) / tck, 2)}
    except Exception:
        return None
for mb in limits:
    lim = mb * 1024 * 1024
    t0 = time.monotonic()
    p = subprocess.Popen([sys.executable, "-m", "qit_solver.http_worker"], cwd=root, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                         preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (lim, lim)))
    p.stdin.write(req); p.stdin.close()
    snap = None
    while p.poll() is None and time.monotonic() - t0 < hang_s:
        time.sleep(0.05)
    if p.poll() is None:
        snap = status(p.pid); os.killpg(p.pid, 9); p.wait(); outcome = "HUNG_KILLED"
    else:
        outcome = "EXITED"
    out, err = p.stdout.read().decode(errors="replace"), p.stderr.read().decode(errors="replace")
    try: kind = json.loads(out).get("kind") or json.loads(out).get("status")
    except Exception: kind = None
    tail = [l for l in err.strip().splitlines()][-1:] if err.strip() else []
    print(json.dumps({"limit_mib": mb, "blas_threads": threads, "outcome": outcome, "rc": p.returncode,
                      "wall_s": round(time.monotonic() - t0, 2), "worker_kind": kind,
                      "stderr_last": [t.replace(root, "<ROOT>")[:160] for t in tail], "hung_snapshot": snap}))
