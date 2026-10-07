"""Task 8 HTTP boundary and service equivalence proofs."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.intake import intake, solve_intake
from qit_solver.model import parse_problem_dict
from qit_solver.registry import create_default_registry
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples/resource_allocation_intake.json").read_text())
SCHED = json.loads((ROOT / "examples/scheduling_intake.json").read_text())


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


def post(client, path, problem, **options):
    return client.post(path, json={"problem": problem, **options})


def assert_error(response, code, status):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    assert set(response.json()["error"]) == {"code", "message", "details"}


def test_health_capabilities_openapi(client):
    with patch("qit_solver.adapter.ExactReferenceAdapter.solve", side_effect=AssertionError("solver invoked")) as adapter:
        assert client.get("/health").json() == {"status": "ok", "service": "qit-solver"}
        adapter.assert_not_called()
    assert client.get("/openapi.json").status_code == 200
    caps = client.get("/v1/capabilities").json()
    assert caps["api_version"] == "v1" and caps["quantum_status"] == "EXPERIMENTAL_ONLY"
    registry = create_default_registry()
    for family, solvers in caps["family_solver_capabilities"].items():
        assert set(solvers) == {sid for sid in registry.list_solver_ids()
                                if family in registry.get(sid).supported_problem_families}
    assert set(caps["family_solver_capabilities"]["constrained_resource_allocation"]) == {
        "exact_reference", "classical_heuristic", "quantum_local"}
    assert set(caps["family_solver_capabilities"]["parallel_machine_scheduling"]) == {
        "exact_reference", "classical_heuristic"}


def test_model_isolation_both_families(client):
    paths = ["qit_solver.adapter.ExactReferenceAdapter.solve",
             "qit_solver.adapter.ClassicalHeuristicAdapter.solve",
             "qit_solver.adapter.QuantumLocalAdapter.solve",
             "qit_solver.scheduling.solve_scheduling_exact",
             "qit_solver.scheduling.solve_scheduling_heuristic"]
    with ExitStack() as stack:
        spies = [stack.enter_context(patch(path, side_effect=AssertionError("solver invoked"))) for path in paths]
        for data in (RA, SCHED):
            result = post(client, "/v1/model", data)
            assert result.status_code == 200 and result.json()["status"] == "READY"
            assert result.json() == intake(data).to_dict()
        assert all(spy.call_count == 0 for spy in spies)


@pytest.mark.parametrize("data,objective", [(RA, "total_cost"), (SCHED, "makespan")])
def test_equivalence_and_compare(client, data, objective):
    canonical = intake(data).canonical_problem.to_dict()
    for mode in ("auto", "compare"):
        direct = solve(parse_problem_dict(canonical), solver_id=mode).to_dict()
        via = post(client, "/v1/solve", canonical, solver=mode)
        assert via.status_code == 200, via.text
        assert via.json() == direct
        assert via.json()["validation_status"] == "VALID"
        assert via.json()["objective_name"] == objective
        assert via.json()["selected_solver"] in ("exact_reference", "classical_heuristic")
        if mode == "compare":
            assert "competition" in via.json()["metadata"]
        direct_intake = solve_intake(data, solver_id=mode).to_dict()
        via_intake = post(client, "/v1/solve-intake", data, solver=mode)
        assert via_intake.status_code == 200 and via_intake.json() == direct_intake


@pytest.mark.parametrize("path", ["/v1/model", "/v1/solve", "/v1/solve-intake"])
def test_bad_envelopes(client, path):
    assert_error(client.post(path), "INVALID_REQUEST", 400)
    assert_error(client.post(path, data='{"problem":'), "INVALID_REQUEST", 400)
    assert_error(client.post(path, json={}), "INVALID_REQUEST", 400)
    for value in ([], "bad", None):
        assert_error(client.post(path, json={"problem": value}), "INVALID_REQUEST", 400)
    assert_error(client.post(path, json={"problem": RA, "allow_unsafe_exact": True}), "INVALID_REQUEST", 400)
    assert_error(client.post(path, json={"problem": RA, "unknown": 1}), "INVALID_REQUEST", 400)
    assert_error(client.post(path, data='{"problem":{"x":NaN}}'), "INVALID_REQUEST", 400)
    assert_error(client.post(path, data='{"problem":{"x":Infinity}}'), "INVALID_REQUEST", 400)
    assert_error(client.post(path, data='{"problem":{"x":1e999}}'), "INVALID_REQUEST", 400)


def test_bad_solver_strict_and_quantum(client):
    assert_error(post(client, "/v1/solve", intake(RA).canonical_problem.to_dict(), solver="bogus"), "UNSUPPORTED_SOLVER", 422)
    assert_error(post(client, "/v1/solve", intake(RA).canonical_problem.to_dict(), solver=[]), "INVALID_REQUEST", 400)
    assert_error(post(client, "/v1/model", RA, strict="false"), "INVALID_REQUEST", 400)
    assert_error(post(client, "/v1/solve-intake", RA, strict="false"), "INVALID_REQUEST", 400)
    for value in ([], {"shots": "10"}, {"shots": 20000}, {"max_total_shots": 20000}, {"bad": 1},
                  {"quantum_strategy": "parameter_search", "gamma_grid": [1] * 17}):
        assert_error(post(client, "/v1/solve-intake", RA, solver="quantum_local", quantum=value), "INVALID_REQUEST", 400)
    assert_error(post(client, "/v1/solve-intake", RA, quantum={}), "INVALID_REQUEST", 400)


def test_intake_status_policy(client):
    cases = [(dict(RA, operations=["X"], machines=["M"], durations={"X": {"M": 1}}),
              "AMBIGUOUS", "INTAKE_AMBIGUOUS", 409),
             ({k: v for k, v in RA.items() if k != "resource_limits"},
              "NEEDS_CLARIFICATION", "INTAKE_NEEDS_CLARIFICATION", 409),
             (dict(RA, objective="maximize_profit"), "UNSUPPORTED", "INTAKE_UNSUPPORTED", 422),
             (dict(RA, costs={"wrong": {}}), "INVALID", "INTAKE_INVALID", 422)]
    for data, status, code, http_status in cases:
        model = post(client, "/v1/model", data)
        assert model.status_code == 200 and model.json()["status"] == status
        result = post(client, "/v1/solve-intake", data)
        assert_error(result, code, http_status)
        assert result.json()["error"]["details"]["intake"] == model.json()


def test_invalid_canonical_and_quantum_boundary(client):
    assert_error(post(client, "/v1/solve", {"problem_type": "constrained_resource_allocation"}), "INVALID_PROBLEM", 400)
    assert_error(post(client, "/v1/solve-intake", SCHED, solver="quantum_local"), "UNSUPPORTED_CAPABILITY", 422)
    assert_error(post(client, "/v1/solve", intake(SCHED).canonical_problem.to_dict(), solver="quantum_local"), "UNSUPPORTED_CAPABILITY", 422)


def test_exact_guard(client):
    problem = intake(RA).canonical_problem.to_dict()
    problem["tasks"] = [f"T{i}" for i in range(16)]
    problem["capacities"] = {"R1": 16, "R2": 16}
    problem["cost_matrix"] = {task: {"R1": 1, "R2": 2} for task in problem["tasks"]}
    problem["task_eligibility"] = {task: ["R1", "R2", "DROP"] for task in problem["tasks"]}
    problem["drop_penalties"] = {task: 10 for task in problem["tasks"]}
    assert_error(post(client, "/v1/solve", problem, solver="exact_reference"), "EXACT_SAFETY_BOUND", 422)


def test_quantum_actual_pipeline(client):
    with patch("qit_solver.quantum_search.execute_local_quantum_pipeline",
               wraps=__import__("qit_solver.quantum_search", fromlist=["execute_local_quantum_pipeline"]).execute_local_quantum_pipeline) as simulation:
        response = post(client, "/v1/solve-intake", RA, solver="quantum_local", quantum={"shots": 128, "seed": 7})
    assert simulation.call_count == 1
    if response.status_code == 200:
        body = response.json()
        assert body["selected_solver"] == "quantum_local" and body["validation_status"] == "VALID"
    else:
        assert response.json()["error"]["code"] in {"SOLVER_EXECUTION_FAILED", "SOLUTION_VALIDATION_FAILED"}


def test_failure_handling_and_isolation(client):
    canonical = intake(RA).canonical_problem.to_dict()
    with patch("qit_solver.adapter.ExactReferenceAdapter.solve", side_effect=RuntimeError("secret traceback marker")):
        response = post(client, "/v1/solve", canonical, solver="exact_reference")
        assert_error(response, "SOLVER_EXECUTION_FAILED", 422)
        assert "Traceback" not in response.text
    with patch("qit_solver.api.solve", side_effect=RuntimeError("secret traceback marker")):
        response = post(client, "/v1/solve", canonical)
        assert_error(response, "INTERNAL_ERROR", 500)
        assert "secret traceback marker" not in response.text
    bad = CandidateAssignment(assignment={"A": "R1"}, solver_reported_objective=1,
                              solver_id="exact_reference", solver_status="OPTIMAL")
    with patch("qit_solver.adapter.ExactReferenceAdapter.solve", return_value=bad):
        assert_error(post(client, "/v1/solve", canonical, solver="exact_reference"),
                     "SOLUTION_VALIDATION_FAILED", 422)


def test_concurrent_request_isolation(client):
    canonical = intake(RA).canonical_problem.to_dict()
    requests = [(canonical, "exact_reference"), (canonical, "classical_heuristic"),
                (intake(SCHED).canonical_problem.to_dict(), "exact_reference"),
                (intake(SCHED).canonical_problem.to_dict(), "classical_heuristic")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda item: post(client, "/v1/solve", item[0], solver=item[1]), requests))
    for response, (problem, mode) in zip(responses, requests):
        assert response.status_code == 200, response.text
        assert response.json()["problem_id"] == problem["problem_id"]
        assert response.json()["selected_solver"] == mode
        assert response.json()["validation_status"] == "VALID"
