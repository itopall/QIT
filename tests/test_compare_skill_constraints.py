"""#492: /v1/decision/compare yetenek kısıtlı CRA yüklerinde 500 döndürmemeli.

Kök neden: ``classical_heuristic`` aday kümesini ``get_eligible_options`` ile alıyor,
``required_skills`` / ``available_skills`` ve ``min_workload`` / ``max_workload`` sınırlarını
gözetmiyordu. Büyük problemlerde compare yalnız sezgiseli koştuğundan geçerli aday kalmıyor ve
HTTP alt süreci genel ``solver_error`` (500) döndürüyordu.
"""
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.exceptions import InfeasibleAllocationError, SolverExecutionError
from qit_solver.model import parse_problem_dict
from qit_solver.service import solve, solve_competition
from qit_solver.validator import validate_candidate_solution

TASKS = [f"T{i:02d}" for i in range(16)]
RESOURCES = ["R1", "R2", "R3", "R4"]


def skilled_problem(**overrides):
    """16 görev x 4 kaynak (4^16 arama uzayı: exact_reference compare'de güvenlik sınırıyla atlanır).

    R1 her görev için en ucuz kaynaktır ama hiç yeteneği yoktur; çift görevler ``weld`` ister
    (yalnız R2 ve R3'te var). Yeteneği gözetmeyen açgözlü kurulum çift görevleri R1'e atar.
    ``min_workload`` R4'ü de kullanmaya zorlar (R4 hep en pahalısıdır).
    """
    problem = {
        "problem_id": "issue-492-skilled-cra",
        "problem_type": "constrained_resource_allocation",
        "tasks": TASKS,
        "resources": RESOURCES,
        "capacities": {r: 6 for r in RESOURCES},
        "drop_enabled": False,
        "cost_matrix": {t: {"R1": 1.0, "R2": 2.0 + (i % 3), "R3": 3.0 + (i % 2), "R4": 6.0}
                        for i, t in enumerate(TASKS)},
        "required_skills": {t: (["weld"] if i % 2 == 0 else []) for i, t in enumerate(TASKS)},
        "available_skills": {"R1": [], "R2": ["weld", "paint"], "R3": ["weld"], "R4": ["paint"]},
        "task_workload": {t: 1 + (i % 3) for i, t in enumerate(TASKS)},
        "min_workload": {r: 3 for r in RESOURCES},
        "max_workload": {r: 14 for r in RESOURCES},
    }
    problem.update(overrides)
    return problem


def _assert_valid(problem, assignment):
    from qit_solver.validator import CandidateAssignment
    report = validate_candidate_solution(problem, CandidateAssignment(assignment=assignment))
    assert report.is_structurally_valid and report.is_feasible, report.error_messages
    for t, opt in assignment.items():
        assert problem.is_skill_compatible(t, opt), (t, opt)


def test_heuristic_respects_skills_and_workload_bounds():
    problem = parse_problem_dict(skilled_problem())
    candidate = solve_classical_heuristic(problem)
    _assert_valid(problem, candidate.assignment)
    assert all(candidate.assignment[t] in ("R2", "R3") for i, t in enumerate(TASKS) if i % 2 == 0)


def test_heuristic_respects_workload_bounds_without_skills():
    raw = skilled_problem()
    del raw["required_skills"], raw["available_skills"]
    problem = parse_problem_dict(raw)
    candidate = solve_classical_heuristic(problem)
    _assert_valid(problem, candidate.assignment)


def test_heuristic_unassignable_task_is_proven_infeasible():
    raw = skilled_problem()
    raw["required_skills"] = dict(raw["required_skills"], T00=["laser"])
    with pytest.raises(InfeasibleAllocationError, match="No skill-compatible option"):
        solve_classical_heuristic(parse_problem_dict(raw))


def test_heuristic_skill_gap_uses_drop_when_enabled():
    raw = skilled_problem(drop_enabled=True, drop_option="DROP", drop_penalties={t: 50.0 for t in TASKS})
    raw["required_skills"] = dict(raw["required_skills"], T00=["laser"])
    problem = parse_problem_dict(raw)
    candidate = solve_classical_heuristic(problem)
    assert candidate.assignment["T00"] == "DROP"
    _assert_valid(problem, candidate.assignment)


def test_competition_on_skilled_cra_has_valid_heuristic_winner():
    problem = parse_problem_dict(skilled_problem())
    comp = solve_competition(problem)
    assert "exact_reference" in comp.execution_plan.skipped_solvers
    assert comp.winner_solver == "classical_heuristic"
    _assert_valid(problem, comp.winner_assignment)


def test_decision_compare_http_skilled_cra_returns_200():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/decision/compare", json={"problem": skilled_problem()})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["winner_solver"] == "classical_heuristic"
    rows = {row["solver"]: row for row in body["rows"]}
    assert rows["classical_heuristic"]["valid"] is True
    assert rows["exact_reference"]["status"].startswith("SKIPPED")
    assert body["best_valid_objective"] == rows["classical_heuristic"]["objective"]


def _unprovable_problem():
    """min_workload toplamı (30) toplam iş yükünü (14) aşar: çözümsüz, ama 3^14 uzayda exact atlanır
    ve sezgisel çözümsüzlüğü kanıtlayamaz."""
    tasks = [f"T{i:02d}" for i in range(14)]
    resources = ["R1", "R2", "R3"]
    return {"problem_id": "issue-492-no-valid-candidate", "problem_type": "constrained_resource_allocation",
            "tasks": tasks, "resources": resources, "capacities": {r: 14 for r in resources},
            "drop_enabled": False,
            "cost_matrix": {t: {r: 1 + (i + j) % 3 for j, r in enumerate(resources)} for i, t in enumerate(tasks)},
            "min_workload": {r: 10 for r in resources}}


def test_compare_no_valid_candidate_in_process_error_is_prefixed():
    with pytest.raises(SolverExecutionError, match=r"^NO_VALID_CANDIDATE: Competition mode failed") as info:
        solve(parse_problem_dict(_unprovable_problem()), solver_id="compare")
    assert not isinstance(info.value, InfeasibleAllocationError)


def test_decision_compare_http_no_valid_candidate_returns_422_not_500():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/decision/compare", json={"problem": _unprovable_problem()})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "NO_VALID_CANDIDATE"


def _laser_problem():
    raw = skilled_problem()
    raw["required_skills"] = dict(raw["required_skills"], T00=["laser"])
    return raw


def test_compare_surfaces_heuristic_structural_infeasibility_proof():
    # Koordinatör bulgusu 1: sezgiselin yapısal kanıtı "geçerli aday yok"a dönüşmemeli.
    with pytest.raises(InfeasibleAllocationError, match="No skill-compatible option"):
        solve(parse_problem_dict(_laser_problem()), solver_id="compare")


@pytest.mark.parametrize("path,extra", [("/v1/decision/compare", {}),
                                        ("/v1/solve", {"solver": "classical_heuristic"})])
def test_http_structural_infeasibility_returns_no_feasible_allocation(path, extra):
    # Koordinatör bulguları 1 ve 2: kod NO_FEASIBLE_ALLOCATION, ileti yönteme bağlı değil.
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post(path, json={"problem": _laser_problem(), **extra})
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "NO_FEASIBLE_ALLOCATION"
    assert "kanıtlandı" in error["message"] and "Tam arama" not in error["message"]
