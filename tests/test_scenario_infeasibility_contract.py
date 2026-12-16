"""#495, #496: senaryo çözümsüzlük süzgeci kaynak tahsisinde (CRA) yanıt sözleşmesi.

Önceden (PR #494 koordinatör incelemesi bulgu 4 ve 5):
- açık ``classical_heuristic`` + çözümsüz senaryo → sezgisel iletisi belirteçlerle eşleşmiyordu → HTTP 500;
- ``auto``/``cp_sat`` + CP-SAT kanıtı → ileti belirteç süzgecine takılıyor, ``isinstance`` dalına
  ulaşılmıyordu → ``PROVEN_INFEASIBLE`` etkisi yerine 422 ``NO_FEASIBLE_ALLOCATION`` hatası.

Sözleşme: kanıtlı çözümsüzlük 200 + ``impact.outcome == PROVEN_INFEASIBLE``; kanıtsız sezgisel
başarısızlığı 200 + ``NO_SOLUTION_FOUND`` (``proof`` null, çizelgelemedeki ``HEURISTIC_NO_SCHEDULE``
ile aynı); isteğin kendi problemi sezgiselle çözülemezse 422 ``HEURISTIC_NO_ALLOCATION``.
"""
import pytest
from fastapi.testclient import TestClient

from qit_solver import decision
from qit_solver.api import _service_error, app
from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.exceptions import (HEURISTIC_NO_ALLOCATION_MARKER, InfeasibleAllocationError, SolverExecutionError,
                                   is_heuristic_no_allocation)
from qit_solver.model import parse_problem_dict

TASKS = [f"T{i:02d}" for i in range(16)]
RESOURCES = ["R1", "R2", "R3", "R4"]
# Toplam kapasite R2 sıfırlandıktan sonra da görev sayısını karşılar (yapısal toplam kapasite
# denetimi tetiklenmez), ama yalnız R2/R3'e uygun altı görev R3'ün beş birimine sığmaz.
CLOSE_R2 = {"type": "capacity", "resource": "R2", "capacity": 0}


def cra_problem(**overrides):
    """16 görev x 4 kaynak: arama uzayı 4^16, ``auto`` exact_reference yerine CP-SAT seçer."""
    problem = {
        "problem_id": "issue-497-scenario-cra",
        "problem_type": "constrained_resource_allocation",
        "tasks": TASKS,
        "resources": RESOURCES,
        "capacities": {"R1": 6, "R2": 5, "R3": 5, "R4": 6},
        "task_eligibility": {t: ["R2", "R3"] for t in TASKS[:6]},
        "drop_enabled": False,
        "cost_matrix": {t: {"R1": 1.0 + (i % 2), "R2": 2.0 + (i % 3), "R3": 3.0, "R4": 4.0 + (i % 2)}
                        for i, t in enumerate(TASKS)},
    }
    problem.update(overrides)
    return problem


@pytest.fixture(scope="module")
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def _scenario(client, solver, problem=None, operation=CLOSE_R2):
    return client.post("/v1/decision/scenario",
                       json={"problem": problem or cra_problem(), "operation": operation, "solver": solver})


def _assert_infeasible_impact(body, outcome, proof):
    assert body["scenario"] is None
    assert body["baseline"]["analysis"]["validation_status"] == "VALID"
    assert body["scenario_problem"]["capacities"]["R2"] == 0
    impact = body["impact"]
    assert impact["feasible"] is False
    assert impact["outcome"] == outcome
    assert impact["proof"] == proof
    assert impact["message"] == "Bu senaryoda geçerli çözüm bulunamadı."
    return impact


def test_heuristic_scenario_without_proof_is_no_solution_found_not_500(client):
    response = _scenario(client, "classical_heuristic")
    assert response.status_code == 200, response.text
    impact = _assert_infeasible_impact(response.json(), "NO_SOLUTION_FOUND", None)
    assert HEURISTIC_NO_ALLOCATION_MARKER in impact["reason"]


@pytest.mark.parametrize("solver", ["auto", "cp_sat"])
def test_cp_sat_proof_in_scenario_is_proven_infeasible_impact(client, solver):
    response = _scenario(client, solver)
    assert response.status_code == 200, response.text
    impact = _assert_infeasible_impact(response.json(), "PROVEN_INFEASIBLE", "complete_exact_search")
    assert "cp_sat" in impact["reason"] or "CP-SAT" in impact["reason"]


def test_auto_selects_cp_sat_for_this_size():
    """Önceki testin CP-SAT kanıt yolunu sınadığını sabitler (exact_reference yolu ayrıca vardı)."""
    baseline = decision.solve_and_analyze(parse_problem_dict(cra_problem()), "auto")
    assert baseline["result"]["solver_id"] == "cp_sat"


def test_exact_reference_proof_in_scenario_stays_proven_infeasible():
    small = cra_problem(tasks=TASKS[:4], capacities={"R1": 2, "R2": 2, "R3": 1, "R4": 2},
                        task_eligibility={t: ["R2", "R3"] for t in TASKS[:3]},
                        cost_matrix={t: {r: 1.0 for r in RESOURCES} for t in TASKS[:4]})
    result = decision.scenario(parse_problem_dict(small), CLOSE_R2, "exact_reference")
    assert result["impact"]["outcome"] == "PROVEN_INFEASIBLE"
    assert result["impact"]["proof"] == "complete_exact_search"


def test_heuristic_failure_on_request_problem_is_422_not_500(client):
    infeasible = cra_problem(capacities={"R1": 6, "R2": 0, "R3": 5, "R4": 6})
    solve = client.post("/v1/solve", json={"problem": infeasible, "solver": "classical_heuristic"})
    assert solve.status_code == 422, solve.text
    assert solve.json()["error"]["code"] == "HEURISTIC_NO_ALLOCATION"
    assert "kanıtlanmadı" in solve.json()["error"]["message"]
    baseline = _scenario(client, "classical_heuristic", problem=infeasible,
                         operation={"type": "capacity", "resource": "R1", "capacity": 6})
    assert baseline.status_code == 422, baseline.text
    assert baseline.json()["error"]["code"] == "HEURISTIC_NO_ALLOCATION"


def test_heuristic_message_carries_the_marker():
    """Sınıflama ileti ifadesine dayanır; sezgiselin iletisi değişirse burada kırılır."""
    problem = parse_problem_dict(cra_problem(capacities={"R1": 6, "R2": 0, "R3": 5, "R4": 6}))
    with pytest.raises(SolverExecutionError) as info:
        solve_classical_heuristic(problem)
    assert not isinstance(info.value, InfeasibleAllocationError)
    assert is_heuristic_no_allocation(info.value)


def test_marker_never_overrides_a_proof():
    assert not is_heuristic_no_allocation(InfeasibleAllocationError(HEURISTIC_NO_ALLOCATION_MARKER))
    assert not is_heuristic_no_allocation(ValueError(HEURISTIC_NO_ALLOCATION_MARKER))
    assert is_heuristic_no_allocation(SolverExecutionError(f"Solver 'classical_heuristic' failed: {HEURISTIC_NO_ALLOCATION_MARKER}"))


def test_in_process_service_error_maps_heuristic_failure_to_422():
    err = _service_error(SolverExecutionError(f"Solver 'classical_heuristic' failed: {HEURISTIC_NO_ALLOCATION_MARKER} x"))
    assert (err.code, err.status) == ("HEURISTIC_NO_ALLOCATION", 422)
    proven = _service_error(InfeasibleAllocationError("CP-SAT proved problem 'p' is mathematically infeasible."))
    assert (proven.code, proven.status) == ("NO_FEASIBLE_ALLOCATION", 422)


@pytest.mark.parametrize("message", [
    "SOLVER_TIMEOUT: Solver 'cp_sat' timed out before finding a feasible solution.",
    "Solver 'classical_heuristic' failed: unexpected crash",
])
def test_unrelated_solver_errors_are_not_swallowed_as_impact(monkeypatch, message):
    real = decision.solve_and_analyze
    calls = []

    def fake(problem, solver_id, **kwargs):
        calls.append(solver_id)
        if len(calls) == 2:
            raise SolverExecutionError(message)
        return real(problem, solver_id, **kwargs)

    monkeypatch.setattr(decision, "solve_and_analyze", fake)
    with pytest.raises(SolverExecutionError, match=message.split(":")[0]):
        decision.scenario(parse_problem_dict(cra_problem()), CLOSE_R2, "classical_heuristic")
