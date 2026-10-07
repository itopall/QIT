"""Task 9 acceptance checks. Run directly; independent oracles use only fixture data."""

from __future__ import annotations

import copy
import itertools
import json
import math
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qit_solver import (CandidateAssignment, ScheduledJob, SchedulingCandidate, intake,
                        parse_problem_dict, solve, solve_competition, solve_intake)
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
RA = "constrained_resource_allocation"
SCH = "parallel_machine_scheduling"


def ra(name, rows, caps, *, eligibility=None, drop=False, penalties=None):
    tasks = list(rows)
    resources = list(caps)
    data = {"problem_id": name, "problem_type": RA, "tasks": tasks, "resources": resources,
            "capacities": caps, "cost_matrix": rows, "drop_enabled": drop}
    if eligibility is not None:
        data["task_eligibility"] = eligibility
    if penalties is not None:
        data["drop_penalties"] = penalties
    return data


def sch(name, rows, *, eligibility=None, release=None):
    data = {"problem_id": name, "problem_type": SCH, "jobs": list(rows),
            "machines": sorted(set(itertools.chain.from_iterable(row for row in rows.values()))),
            "processing_times": rows}
    if eligibility is not None:
        data["job_eligibility"] = eligibility
    if release is not None:
        data["release_times"] = release
    return data


RA_CASES = {
    "RA-1": ra("RA-1", {"A": {"R1": 2, "R2": 4}, "B": {"R1": 3, "R2": 1}}, {"R1": 2, "R2": 2}),
    "RA-2": ra("RA-2", {"A": {"R1": 1, "R2": 5}, "B": {"R1": 1, "R2": 3}, "C": {"R1": 1, "R2": 2}}, {"R1": 1, "R2": 2}),
    "RA-3": ra("RA-3", {"A": {"R1": 2}, "B": {"R1": 3, "R2": 1}, "C": {"R2": 2}}, {"R1": 2, "R2": 2}, eligibility={"A": ["R1"], "B": ["R1", "R2"], "C": ["R2"]}),
    "RA-4": ra("RA-4", {"A": {"R1": 5}, "B": {"R1": 1}}, {"R1": 1}, drop=True, penalties={"A": 2, "B": 9}),
    "RA-5": ra("RA-5", {"A": {"R1": 3, "R2": 1}, "B": {"R1": 1, "R2": 3}}, {"R1": 1, "R2": 1}),
    "RA-8": ra("RA-8", {"A": {"R1": 1, "R2": 1}, "B": {"R1": 1, "R2": 1}}, {"R1": 1, "R2": 1}),
}
RA_CASES["RA-6"] = ra("RA-6", {f"T{i}": {f"R{k}": 1 + ((i * 3 + k * 5) % 9) for k in range(3)} for i in range(10)}, {f"R{k}": 5 for k in range(3)})
RA_BAD = ra("RA-7", {"A": {"R1": 1}, "B": {"R1": 2}}, {"R1": 1})

SCH_CASES = {
    "SCH-1": sch("SCH-1", {"A": {"M1": 2}, "B": {"M1": 3}}),
    "SCH-2": sch("SCH-2", {"A": {"M1": 2, "M2": 2}, "B": {"M1": 3, "M2": 3}}),
    "SCH-3": sch("SCH-3", {"A": {"M1": 1, "M2": 5}, "B": {"M1": 5, "M2": 1}}),
    "SCH-4": sch("SCH-4", {"A": {"M1": 2, "M2": 4}, "B": {"M1": 4, "M2": 2}}, eligibility={"A": ["M1"], "B": ["M2"]}),
    "SCH-5": sch("SCH-5", {"A": {"M1": 2, "M2": 3}, "B": {"M1": 1, "M2": 2}}, release={"A": 3}),
    "SCH-6": sch("SCH-6", {"A": {"M1": 4, "M2": 4}, "B": {"M1": 4, "M2": 4}, "C": {"M1": 2, "M2": 2}}),
    "SCH-8": sch("SCH-8", {"A": {"M1": 2, "M2": 2}, "B": {"M1": 2, "M2": 2}}),
}
SCH_CASES["SCH-7"] = sch("SCH-7", {f"J{i}": {"M1": 1 + i % 4, "M2": 2 + (i * 2) % 5} for i in range(7)})
SCH_BAD = sch("SCH-9", {"A": {"M1": 2}})
SCH_BAD["job_eligibility"] = {"A": []}


def ra_objective(p, assignment):
    assert set(assignment) == set(p["tasks"])
    usage = {r: 0 for r in p["resources"]}
    total = 0.0
    for task, option in assignment.items():
        allowed = p.get("task_eligibility", {}).get(task, p["resources"] + (["DROP"] if p.get("drop_enabled") else []))
        assert option in allowed
        if option == "DROP":
            assert p.get("drop_enabled")
            total += p.get("drop_penalties", {}).get(task, p["cost_matrix"][task].get("DROP"))
        else:
            usage[option] += 1
            total += p["cost_matrix"][task][option]
    assert all(usage[r] <= p["capacities"][r] for r in usage)
    return float(total)


def ra_optimum(p):
    options = [p.get("task_eligibility", {}).get(t, p["resources"] + (["DROP"] if p.get("drop_enabled") else [])) for t in p["tasks"]]
    values = []
    for choices in itertools.product(*options):
        try:
            values.append(ra_objective(p, dict(zip(p["tasks"], choices))))
        except AssertionError:
            pass
    assert values
    return min(values), values.count(min(values))


def sch_objective(p, solution):
    assert len(solution) == len(p["jobs"])
    assert {x["job_id"] for x in solution} == set(p["jobs"])
    intervals = {m: [] for m in p["machines"]}
    for x in solution:
        j, m, start, end = x["job_id"], x["machine_id"], x["start_time"], x["completion_time"]
        assert m in p.get("job_eligibility", {}).get(j, p["machines"])
        assert math.isfinite(start) and math.isfinite(end) and start >= p.get("release_times", {}).get(j, 0)
        assert math.isclose(end - start, p["processing_times"][j][m], abs_tol=1e-9)
        intervals[m].append((start, end))
    for jobs in intervals.values():
        for left, right in zip(sorted(jobs), sorted(jobs)[1:]):
            assert left[1] <= right[0] + 1e-9
    return float(max(x["completion_time"] for x in solution))


def sch_optimum(p):
    # Independent exhaustive order and machine assignment for small cases.
    best = math.inf
    hits = 0
    for order in itertools.permutations(p["jobs"]):
        options = [p.get("job_eligibility", {}).get(j, p["machines"]) for j in order]
        for choices in itertools.product(*options):
            available = {m: 0.0 for m in p["machines"]}
            for j, m in zip(order, choices):
                available[m] = max(available[m], p.get("release_times", {}).get(j, 0)) + p["processing_times"][j][m]
            value = max(available.values())
            if value < best:
                best, hits = value, 1
            elif value == best:
                hits += 1
    return float(best), hits


def checked(p, result):
    d = result.to_dict() if hasattr(result, "to_dict") else result
    assert d["problem_id"] == p["problem_id"] and d["problem_type"] == p["problem_type"]
    assert d["validation_status"] == "VALID"
    assert d["objective_name"] == ("total_cost" if p["problem_type"] == RA else "makespan")
    objective = ra_objective(p, d["solution"]) if p["problem_type"] == RA else sch_objective(p, d["solution"])
    assert math.isclose(objective, d["objective_value"], abs_tol=1e-9)
    return d


def intake_form(p):
    if p["problem_type"] == RA:
        keys = {"tasks": "items", "capacities": "resource_limits", "cost_matrix": "costs", "task_eligibility": "eligible_resources", "drop_enabled": "allow_unassigned", "drop_penalties": "unassigned_penalty"}
        x = {keys.get(k, k): copy.deepcopy(v) for k, v in p.items() if k != "problem_type"}
        x["objective"] = "min_total_cost"
    else:
        keys = {"jobs": "operations", "machines": "workers", "processing_times": "durations", "job_eligibility": "eligible_machines", "release_times": "available_from"}
        x = {keys.get(k, k): copy.deepcopy(v) for k, v in p.items() if k != "problem_type"}
        x["objective"] = "min_makespan"
    return x


def cli(command, p, solver=None):
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as stream:
        json.dump(p, stream)
        name = stream.name
    try:
        cmd = [sys.executable, "-m", "qit_solver", command, name]
        if solver:
            cmd += ["--solver", solver]
        return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=30)
    finally:
        os.unlink(name)


def http(base, method, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


def run():
    evidence = {"resource_allocation_acceptance": {}, "scheduling_acceptance": {}, "classical_quality": {},
                "auto_selection": {}, "compare": {}, "intake": {}, "cli": {}, "http": {},
                "quantum_boundary": {}, "determinism": {}, "concurrency": {}, "performance_observations": {},
                "findings": []}
    gaps = {RA: [], SCH: []}
    for family, cases, medium, oracle, key in ((RA, RA_CASES, "RA-6", ra_optimum, "resource_allocation_acceptance"),
                                                (SCH, SCH_CASES, "SCH-7", sch_optimum, "scheduling_acceptance")):
        for label, data in cases.items():
            p = parse_problem_dict(data)
            t0 = time.perf_counter()
            auto = checked(data, solve(p))
            elapsed = time.perf_counter() - t0
            expected = "classical_heuristic" if label == medium else "exact_reference"
            assert auto["selected_solver"] == expected
            assert [checked(data, solve(p))["selected_solver"] for _ in range(2)] == [expected] * 2
            evidence["auto_selection"][label] = expected
            evidence[key][label] = {"auto_solver": expected, "objective": auto["objective_value"]}
            if label == medium:
                evidence["performance_observations"][label] = round(elapsed, 6)
                try:
                    solve(p, solver_id="exact_reference")
                    raise AssertionError("exact guard bypass")
                except SolverExecutionError:
                    pass
                continue
            optimum, count = oracle(data)
            exact = checked(data, solve(p, solver_id="exact_reference"))
            classical = checked(data, solve(p, solver_id="classical_heuristic"))
            assert exact["objective_value"] == optimum
            gap = classical["objective_value"] - optimum
            assert gap >= -1e-9
            gaps[family].append({"case": label, "absolute_gap": gap, "relative_gap": gap / optimum if optimum > 0 else 0.0, "hit": abs(gap) < 1e-9})
            evidence[key][label].update({"independent_optimum": optimum, "optimal_solution_count": count,
                                          "exact_objective": exact["objective_value"], "classical_objective": classical["objective_value"]})
            if label in ("RA-1", "SCH-1"):
                evidence["performance_observations"][label] = round(elapsed, 6)
        for _ in range(3):
            assert checked(cases["RA-1" if family == RA else "SCH-2"],
                           solve(parse_problem_dict(cases["RA-1" if family == RA else "SCH-2"]), solver_id="compare"))["selected_solver"] == "exact_reference"
        small = cases["RA-8" if family == RA else "SCH-8"]
        comp = solve_competition(parse_problem_dict(small)).to_dict()
        accepted = [c for c in comp["candidates"] if c.get("is_accepted")]
        assert len(accepted) >= 2
        for c in accepted:
            solution = c.get("assignment", c.get("solution"))
            objective = ra_objective(small, solution) if family == RA else sch_objective(small, solution)
            assert objective == c["recalculated_objective"]
        assert comp["winner_solver"] == "exact_reference"
        assert checked(small, comp)["objective_value"] == min(c["recalculated_objective"] for c in accepted)
        evidence["compare"][family] = {"candidate_count": len(comp["candidates"]), "accepted": len(accepted), "winner": comp["winner_solver"]}
        evidence["determinism"][family] = {sid: [checked(small, solve(parse_problem_dict(small), solver_id=sid))["solution"] for _ in range(3)] for sid in ("exact_reference", "classical_heuristic", "auto", "compare")}
        assert all(len({json.dumps(v, sort_keys=True) for v in values}) == 1 for values in evidence["determinism"][family].values())

    for label, bad in (("RA-7", RA_BAD), ("SCH-9", SCH_BAD)):
        try:
            parse_problem_dict(bad)
            raise AssertionError(label + " accepted")
        except ProblemValidationError:
            evidence["resource_allocation_acceptance" if label.startswith("RA") else "scheduling_acceptance"][label] = "REJECTED"

    for family, entries in gaps.items():
        evidence["classical_quality"][family] = {"valid_solution_rate": 1.0, "optimum_hit_rate": sum(x["hit"] for x in entries) / len(entries),
            "mean_relative_gap": sum(x["relative_gap"] for x in entries) / len(entries),
            "worst_relative_gap": max(x["relative_gap"] for x in entries), "cases": entries}

    for p in (RA_CASES["RA-2"], RA_CASES["RA-4"], SCH_CASES["SCH-3"], SCH_CASES["SCH-5"]):
        form = intake_form(p)
        model = intake(form)
        assert model.status == "READY" and model.classification == p["problem_type"]
        assert model.canonical_problem.to_dict() == parse_problem_dict(p).to_dict()
        assert model.field_mappings and model.objective == ("total_cost" if p["problem_type"] == RA else "makespan")
        canonical = checked(p, solve(parse_problem_dict(p), solver_id="exact_reference"))
        modeled = checked(p, solve_intake(form, solver_id="exact_reference"))
        assert canonical["objective_value"] == modeled["objective_value"]
        evidence["intake"][p["problem_id"]] = {"status": model.status, "classification": model.classification,
            "mappings": model.field_mappings, "objective": model.objective, "equivalent_objective": modeled["objective_value"]}

    cases = {"missing_ra": ({k: v for k, v in intake_form(RA_CASES["RA-1"]).items() if k != "resource_limits"}, "NEEDS_CLARIFICATION"),
             "missing_sch": ({k: v for k, v in intake_form(SCH_CASES["SCH-2"]).items() if k != "durations"}, "NEEDS_CLARIFICATION"),
             "ambiguous": ({"problem_id": "amb", "items": ["A"], "operations": ["J"]}, "AMBIGUOUS"),
             "unsupported": ({**intake_form(RA_CASES["RA-1"]), "objective": "maximize_profit"}, "UNSUPPORTED"),
             "invalid": ({**intake_form(RA_CASES["RA-1"]), "resource_limits": {"R1": True, "R2": 1}}, "INVALID")}
    import qit_solver.service as service_module
    old_solve = service_module.solve
    calls = []
    def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("solver executed for non-READY intake")
    service_module.solve = forbidden
    try:
        for label, (data, status) in cases.items():
            assert intake(data).status == status
            try:
                solve_intake(data)
                raise AssertionError(label + " solved")
            except ProblemValidationError:
                pass
            evidence["intake"][label] = status
    finally:
        service_module.solve = old_solve
    assert not calls

    with tempfile.TemporaryDirectory(prefix="qit-task9-"):
        for p in (RA_CASES["RA-1"], SCH_CASES["SCH-2"]):
            form = intake_form(p)
            for command, data, modes in (("solve", p, (None, "exact_reference", "classical_heuristic", "compare")),
                                          ("model", form, (None,)), ("solve-intake", form, (None, "compare"))):
                for mode in modes:
                    process = cli(command, data, mode)
                    assert process.returncode == 0, process.stderr
                    output = json.loads(process.stdout)
                    if command == "model":
                        assert output["status"] == "READY"
                    else:
                        checked(p, output)
                    evidence["cli"][f"{p['problem_id']}:{command}:{mode or 'auto'}"] = process.returncode
            assert cli("solve", {"bad": True}).returncode != 0
        for label, command, data, mode in (("invalid_canonical", "solve", RA_BAD, None),
                                           ("quantum_scheduling", "solve", SCH_CASES["SCH-2"], "quantum_local"),
                                           ("exact_guard", "solve", RA_CASES["RA-6"], "exact_reference"),
                                           ("unsupported_solver", "solve", RA_CASES["RA-1"], "bogus"),
                                           ("ambiguous_intake", "solve-intake", cases["ambiguous"][0], None),
                                           ("missing_intake", "solve-intake", cases["missing_sch"][0], None)):
            process = cli(command, data, mode)
            assert process.returncode != 0
            evidence["cli"]["error:" + label] = process.returncode
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as stream:
            stream.write("{")
            malformed_file = stream.name
        try:
            malformed = subprocess.run([sys.executable, "-m", "qit_solver", "solve", malformed_file],
                                       cwd=ROOT, text=True, capture_output=True, timeout=20)
            assert malformed.returncode != 0
            evidence["cli"]["error:malformed_json"] = malformed.returncode
        finally:
            os.unlink(malformed_file)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "qit_solver.api:app", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                if http(base, "GET", "/health")[0] == 200:
                    break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        else:
            raise AssertionError("HTTP server failed to start")
        assert http(base, "GET", "/health")[1]["status"] == "ok"
        assert http(base, "GET", "/v1/capabilities")[1]["quantum_status"] == "EXPERIMENTAL_ONLY"
        assert "/v1/solve" in http(base, "GET", "/openapi.json")[1]["paths"]
        t0 = time.perf_counter()
        http(base, "GET", "/health")
        evidence["performance_observations"]["http_health_request_seconds"] = round(time.perf_counter() - t0, 6)
        for p in (RA_CASES["RA-1"], SCH_CASES["SCH-2"]):
            form = intake_form(p)
            t0 = time.perf_counter()
            status, modeled = http(base, "POST", "/v1/model", {"problem": form})
            evidence["performance_observations"][p["problem_id"] + "_model_only_seconds"] = round(time.perf_counter() - t0, 6)
            assert status == 200 and modeled["status"] == "READY"
            for route, data in (("/v1/solve", p), ("/v1/solve-intake", form)):
                status, output = http(base, "POST", route, {"problem": data})
                assert status == 200
                checked(p, output)
                py = checked(p, solve(parse_problem_dict(p)))
                cp = cli("solve", p)
                assert cp.returncode == 0
                cli_output = checked(p, json.loads(cp.stdout))
                for field in ("problem_id", "problem_type", "selected_solver", "validation_status", "objective_name", "objective_value", "solution"):
                    assert py[field] == output[field] == cli_output[field]
                evidence["http"][p["problem_id"] + route] = {"status": status, "cross_surface_equal": True}
        errors = [
            ("malformed_json", "/v1/solve", None, b"{"),
            ("missing_problem", "/v1/solve", {}, None),
            ("unsupported_solver", "/v1/solve", {"problem": RA_CASES["RA-1"], "solver": "bogus"}, None),
            ("unsupported_objective", "/v1/solve-intake", {"problem": cases["unsupported"][0]}, None),
            ("ambiguous", "/v1/solve-intake", {"problem": cases["ambiguous"][0]}, None),
            ("missing_info", "/v1/solve-intake", {"problem": cases["missing_ra"][0]}, None),
            ("invalid_canonical", "/v1/solve", {"problem": RA_BAD}, None),
            ("scheduling_quantum", "/v1/solve", {"problem": SCH_CASES["SCH-2"], "solver": "quantum_local"}, None),
            ("exact_guard", "/v1/solve", {"problem": RA_CASES["RA-6"], "solver": "exact_reference"}, None),
            ("nan", "/v1/solve", None, b'{"problem":{"x":NaN}}'),
            ("infinity", "/v1/solve", None, b'{"problem":{"x":Infinity}}'),
            ("bool_as_number", "/v1/solve", {"problem": {**RA_CASES["RA-1"], "capacities": {"R1": True, "R2": 2}}}, None),
            ("conflicting_aliases", "/v1/solve-intake", {"problem": {**intake_form(RA_CASES["RA-1"]), "tasks": ["different"]}}, None),
            ("unknown_strict_field", "/v1/solve-intake", {"problem": {**intake_form(RA_CASES["RA-1"]), "surprise": 1}, "strict": True}, None),
        ]
        for label, path, body, raw in errors:
            status, payload = http(base, "POST", path, body, raw)
            assert status >= 400 and "error" in payload and "Traceback" not in json.dumps(payload)
            evidence["http"]["error:" + label] = {"status": status, "code": payload["error"]["code"]}
        def concurrent(item):
            label, path, body = item
            status, payload = http(base, "POST", path, body)
            return label, status, payload
        requests = [("ra_exact", "/v1/solve", {"problem": RA_CASES["RA-1"], "solver": "exact_reference"}),
                    ("ra_classical", "/v1/solve", {"problem": RA_CASES["RA-2"], "solver": "classical_heuristic"}),
                    ("sch_exact", "/v1/solve", {"problem": SCH_CASES["SCH-2"], "solver": "exact_reference"}),
                    ("sch_classical", "/v1/solve", {"problem": SCH_CASES["SCH-3"], "solver": "classical_heuristic"}),
                    ("model", "/v1/model", {"problem": intake_form(SCH_CASES["SCH-5"]), "strict": True})]
        with ThreadPoolExecutor(max_workers=5) as executor:
            outcomes = list(executor.map(concurrent, requests * 2))
        for label, status, payload in outcomes:
            assert status == 200
            if label == "model":
                assert payload["problem_id"] == "SCH-5" and "selected_solver" not in payload
            else:
                expected_id = {"ra_exact": "RA-1", "ra_classical": "RA-2", "sch_exact": "SCH-2", "sch_classical": "SCH-3"}[label]
                p = (RA_CASES | SCH_CASES)[expected_id]
                checked(p, payload)
                assert payload["selected_solver"] == label.split("_")[1].replace("classical", "classical_heuristic").replace("exact", "exact_reference")
        evidence["concurrency"] = {"requests": len(outcomes), "isolated": True}
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
    assert server.poll() is not None
    evidence["http"]["server_stopped"] = True

    bad_candidate = CandidateAssignment(assignment={"A": "R1"}, solver_id="exact_reference", solver_reported_objective=0)
    try:
        solve(parse_problem_dict(RA_CASES["RA-1"]), solver_id="exact_reference", candidate=bad_candidate)
        raise AssertionError("invalid candidate accepted")
    except SolutionValidationError:
        evidence["http"]["invalid_candidate_rejected_service"] = True

    ra_valid = CandidateAssignment(assignment={"A": "R1", "B": "R2"}, solver_id="classical_heuristic", solver_reported_objective=3)
    ra_false = CandidateAssignment(assignment={"A": "R1", "B": "R1"}, solver_id="exact_reference", solver_reported_objective=0)
    ra_comp = solve_competition(parse_problem_dict(RA_CASES["RA-1"]), candidate_pool_injected=[ra_false, ra_valid]).to_dict()
    assert ra_comp["winner_solver"] == "classical_heuristic" and ra_comp["rejected_candidate_count"] == 1
    sch_valid = SchedulingCandidate([ScheduledJob("A", "M1", 0, 2), ScheduledJob("B", "M2", 0, 3)], "classical_heuristic", reported_makespan=3)
    sch_false = SchedulingCandidate([ScheduledJob("A", "M1", 0, 2), ScheduledJob("B", "M1", 1, 4)], "exact_reference", reported_makespan=1)
    sch_comp = solve_competition(parse_problem_dict(SCH_CASES["SCH-2"]), candidate_pool_injected=[sch_false, sch_valid]).to_dict()
    assert sch_comp["winner_solver"] == "classical_heuristic" and sum(not x["is_accepted"] for x in sch_comp["candidates"]) == 1
    evidence["compare"]["invalid_candidate_cannot_win"] = True

    # Real HTTP transport with an injected internal exception at the public route.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        fault_port = sock.getsockname()[1]
    fault_code = ("import qit_solver.api as a, uvicorn; "
                  "a.solve=lambda *x,**y: (_ for _ in ()).throw(RuntimeError('SECRET_TRACE_TOKEN')); "
                  f"uvicorn.run(a.app, host='127.0.0.1', port={fault_port})")
    fault_server = subprocess.Popen([sys.executable, "-c", fault_code], cwd=ROOT,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fault_base = f"http://127.0.0.1:{fault_port}"
    try:
        for _ in range(100):
            try:
                if http(fault_base, "GET", "/health")[0] == 200:
                    break
            except urllib.error.URLError:
                time.sleep(0.1)
        else:
            raise AssertionError("fault server failed to start")
        status, response = http(fault_base, "POST", "/v1/solve", {"problem": RA_CASES["RA-1"]})
        assert status == 500 and response["error"]["code"] == "INTERNAL_ERROR"
        assert "SECRET_TRACE_TOKEN" not in json.dumps(response) and "Traceback" not in json.dumps(response)
        evidence["http"]["internal_exception_sanitized"] = True
    finally:
        fault_server.terminate()
        fault_server.wait(timeout=10)

    qcase = ra("Q-small", {"A": {"R1": 1, "R2": 3}, "B": {"R1": 3, "R2": 1}}, {"R1": 1, "R2": 1})
    q = checked(qcase, solve(parse_problem_dict(qcase), solver_id="quantum_local", quantum_config={"shots": 128, "seed": 20261005}))
    assert q["selected_solver"] == "quantum_local"
    assert q["metadata"]["backend_type"] == "AerSimulator (local ideal statevector)"
    q2 = checked(qcase, solve(parse_problem_dict(qcase), solver_id="quantum_local", quantum_config={"shots": 128, "seed": 20261005}))
    assert q["solution"] == q2["solution"] and q["objective_value"] == q2["objective_value"]
    try:
        solve(parse_problem_dict(SCH_CASES["SCH-2"]), solver_id="quantum_local")
        raise AssertionError("scheduling quantum accepted")
    except SolverExecutionError:
        pass
    evidence["quantum_boundary"] = {"status": "EXPERIMENTAL_ONLY", "solver": q["selected_solver"],
        "objective": q["objective_value"], "backend": q["metadata"]["backend_type"],
        "shots": q["metadata"]["shots"], "seed": q["metadata"]["seed"],
        "local_simulator": True, "repeat_equal": True, "scheduling_rejected": True}
    return evidence


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
