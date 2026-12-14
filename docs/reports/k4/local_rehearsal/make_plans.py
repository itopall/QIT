"""Yerel ön prova planları (kanıt değil). Kullanım: make_plans.py discover | s1 <a_users> | ..."""
import hashlib, json, pathlib, sys
R = pathlib.Path("/home/vest/qit_k4_rehearsal")
WT = pathlib.Path("/home/vest/QIT-worktrees/372-local-k4-rehearsal")
P = R / "plans"; PL = P / "payloads"; PL.mkdir(parents=True, exist_ok=True)

def payload(name, problem_path, solver="auto"):
    body = json.dumps({"problem": json.loads((WT / problem_path).read_text()), "solver": solver},
                      ensure_ascii=False, sort_keys=True).encode()
    f = PL / f"{name}.json"; f.write_bytes(body)
    return {"path": f"payloads/{name}.json", "sha256": hashlib.sha256(body).hexdigest()}

def write(name, plan):
    f = P / f"{name}.json"; f.write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    print(name, hashlib.sha256(f.read_bytes()).hexdigest())

aliases = [f"u{i:02d}" for i in range(1, 31)]
mode = sys.argv[1]
if mode == "discover":
    write("discover", {"schema": "qit.k4.plan.v1", "scenario": "S9", "phase": "discover",
        "payloads": {"small": payload("small", "examples/parallel_machine_scheduling_sample.json")},
        "users": [{"alias": a, "start_at_s": i * 0.3, "actions": [
            {"label": "solve_discover", "method": "POST", "path": "/v1/decision/solve", "payload": "small"}]}
            for i, a in enumerate(aliases)]})
elif mode == "probe_large":
    write("probe_large", {"schema": "qit.k4.plan.v1", "scenario": "S9", "phase": "probe",
        "payloads": {"large": payload("large", "fixtures/pilot_uat/pilot_large_feasible_120x8.json")},
        "users": [{"alias": "u01", "actions": [
            {"label": "solve_probe", "method": "POST", "path": "/v1/decision/solve", "payload": "large"}]}]})
elif mode == "s1":
    m = json.loads((P / "user_instance_map.json").read_text())
    A = m["a"]; mon = m["b"][0]
    base = json.loads((R / "etc" / "credentials.json").read_text())
    creds, users = {}, []
    solve = {"method": "POST", "path": "/v1/solve", "payload": "s1solve", "label": "solve"}
    stages = [(1, 0.0), (2, 15.0), (7, 35.0), (9, 80.0)]
    for k, t in stages:
        for j in range(k):
            alias = f"k{k}_{A[j]}"; creds[alias] = base[A[j]]
            users.append({"alias": alias, "start_at_s": t, "actions": [dict(solve, concurrency=k, phase=f"k{k}")]})
    for alias in ("same1", "same2"):
        creds[alias] = base[A[0]]
        users.append({"alias": alias, "start_at_s": 125.0, "actions": [
            {"method": "POST", "path": "/v1/solve", "payload": "s1solve", "label": "solve_same_user", "phase": "same_user"}]})
    creds["mon"] = base[mon]
    users.append({"alias": "mon", "start_at_s": 0.0, "repeat_until_s": 140.0, "think_time_s": 2.0,
                  "actions": [{"method": "GET", "path": "/health", "label": "health", "phase": "monitor"}]})
    body = json.dumps({"problem": json.loads((WT / "fixtures/pilot_uat/pilot_large_feasible_120x8.json").read_text()),
                       "solver": "cp_sat", "cp_sat": {"time_limit": 8}}, sort_keys=True).encode()
    (PL / "s1solve.json").write_bytes(body)
    cf = R / "etc" / "credentials_s1.json"; cf.write_text(json.dumps(creds)); cf.chmod(0o600)
    write("S1", {"schema": "qit.k4.plan.v1", "scenario": "S1", "users": users,
                 "payloads": {"s1solve": {"path": "payloads/s1solve.json", "sha256": hashlib.sha256(body).hexdigest()}}})
