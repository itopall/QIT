"""Yerel ön prova planları (kanıt değil). Kullanım: make_plans.py discover | s1 <a_users> | ..."""
import hashlib, json, pathlib, sys
R = pathlib.Path("/home/vest/qit_k4_rehearsal")
WT = pathlib.Path("/home/vest/qit_k4_rehearsal/current")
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
elif mode == "s2":
    # Kısaltılmış S2 (yerel prova): 15 dk, 10 kullanıcı (her örnekte 5), iki problem tipi, karışık çözüm türleri.
    m = json.loads((P / "user_instance_map.json").read_text())
    users_a, users_b = m["a"][:5], m["b"][:5]
    base = json.loads((R / "etc" / "credentials.json").read_text())
    pay = {}
    def body(name, problem_path, extra):
        b = dict({"problem": json.loads((WT / problem_path).read_text())}, **extra)
        raw = json.dumps(b, sort_keys=True).encode(); (PL / f"{name}.json").write_bytes(raw)
        pay[name] = {"path": f"payloads/{name}.json", "sha256": hashlib.sha256(raw).hexdigest()}
    body("s2_sched_auto", "fixtures/pilot_uat/pilot_large_feasible_120x8.json", {"solver": "auto"})
    body("s2_sched_cpsat", "fixtures/pilot_uat/pilot_large_feasible_120x8.json", {"solver": "cp_sat", "cp_sat": {"time_limit": 8}})
    body("s2_alloc", "examples/resource_allocation_sample.json", {"solver": "auto"})
    body("s2_compare", "examples/parallel_machine_scheduling_sample.json", {})
    acts = [
        {"label": "page", "method": "GET", "path": "/"},
        {"label": "capabilities", "method": "GET", "path": "/v1/capabilities"},
        {"label": "solve_sched", "method": "POST", "path": "/v1/decision/solve", "payload": "s2_sched_auto", "problem_type": "production_scheduling"},
        {"label": "solve_cpsat", "method": "POST", "path": "/v1/solve", "payload": "s2_sched_cpsat", "problem_type": "production_scheduling"},
        {"label": "solve_alloc", "method": "POST", "path": "/v1/decision/solve", "payload": "s2_alloc", "problem_type": "constrained_resource_allocation"},
        {"label": "solve_compare", "method": "POST", "path": "/v1/decision/compare", "payload": "s2_compare", "problem_type": "production_scheduling"},
        {"label": "health", "method": "GET", "path": "/health"},
    ]
    creds, users = {}, []
    for i, u in enumerate(users_a + users_b):
        creds[u] = base[u]
        users.append({"alias": u, "start_at_s": i * 3.0, "repeat_until_s": float(sys.argv[2]), "think_time_s": 12.0,
                      "actions": acts[i % len(acts):] + acts[:i % len(acts)]})
    cf = R / "etc" / "credentials_s2.json"; cf.write_text(json.dumps(creds)); cf.chmod(0o600)
    write("S2", {"schema": "qit.k4.plan.v1", "scenario": "S2", "users": users, "payloads": pay})
elif mode == "s10":
    # S10 (yerel prova): yük altında örnek a'nın ana süreci kill -9 (t≈20 s, operatör betiği).
    m = json.loads((P / "user_instance_map.json").read_text())
    A, B = m["a"], m["b"]
    base = json.loads((R / "etc" / "credentials.json").read_text())
    pay = {}
    for name, path, extra in (("s10_load", "fixtures/pilot_uat/pilot_large_feasible_120x8.json", {"solver": "cp_sat", "cp_sat": {"time_limit": 8}}),
                              ("s10_quick", "examples/parallel_machine_scheduling_sample.json", {"solver": "auto"})):
        raw = json.dumps(dict({"problem": json.loads((WT / path).read_text())}, **extra), sort_keys=True).encode()
        (PL / f"{name}.json").write_bytes(raw); pay[name] = {"path": f"payloads/{name}.json", "sha256": hashlib.sha256(raw).hexdigest()}
    creds, users = {}, []
    for u in A[:3]:  # a üzerinde arıza anında uçuşta olan çözümler
        creds["load_" + u] = base[u]
        users.append({"alias": "load_" + u, "start_at_s": 0.0, "repeat_until_s": 30.0, "think_time_s": 0.5,
                      "actions": [{"label": "solve_load", "method": "POST", "path": "/v1/solve", "payload": "s10_load"}]})
    for u in A[3:6]:  # arızadan sonra gönderilen yeni çözümler (RTO ölçütü)
        creds["rec_" + u] = base[u]
        users.append({"alias": "rec_" + u, "start_at_s": 21.0, "repeat_until_s": 70.0, "think_time_s": 2.0,
                      "actions": [{"label": "recovery_solve", "method": "POST", "path": "/v1/decision/solve", "payload": "s10_quick"}]})
    for u in B[:2]:  # diğer örnek
        creds["oth_" + u] = base[u]
        users.append({"alias": "oth_" + u, "start_at_s": 0.0, "repeat_until_s": 70.0, "think_time_s": 2.0,
                      "actions": [{"label": "other_instance", "method": "GET", "path": "/v1/capabilities"}]})
    creds["mon"] = base[B[2]]
    users.append({"alias": "mon", "start_at_s": 0.0, "repeat_until_s": 70.0, "think_time_s": 1.0,
                  "actions": [{"label": "health", "method": "GET", "path": "/health"}]})
    cf = R / "etc" / "credentials_s10.json"; cf.write_text(json.dumps(creds)); cf.chmod(0o600)
    write("S10", {"schema": "qit.k4.plan.v1", "scenario": "S10", "users": users, "payloads": pay})
elif mode == "smoke":
    raw = json.dumps({"problem": json.loads((WT / "examples/parallel_machine_scheduling_sample.json").read_text()), "solver": "auto"}, sort_keys=True).encode()
    (PL / "smoke.json").write_bytes(raw)
    write("smoke", {"schema": "qit.k4.plan.v1", "scenario": "S9", "phase": "rollback_smoke",
        "payloads": {"smoke": {"path": "payloads/smoke.json", "sha256": hashlib.sha256(raw).hexdigest()}},
        "users": [{"alias": a, "actions": [{"label": "solve_smoke", "method": "POST", "path": "/v1/decision/solve", "payload": "smoke"}]}
                  for a in ("u01", "u06")]})
