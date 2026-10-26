"""Task OPT-18A: End-to-end acceptance tests for OR-Tools CP-SAT operational integration.

Verifies the 12 required acceptance scenarios:
1. API explicit CP-SAT solve succeeds.
2. API auto selection routes supported problems to CP-SAT.
3. CLI explicit CP-SAT solve succeeds.
4. CLI CP-SAT flags reach the adapter.
5. Web UI includes CP-SAT in both selectors.
6. Certified optimum is correctly represented in evidence.
7. FEASIBLE is never mislabeled OPTIMAL.
8. INFEASIBLE returns a valid structured outcome.
9. UNKNOWN without an assignment does not trigger solution validation.
10. Invalid configuration is rejected.
11. Existing solver modes continue working.
12. Independent validation confirms returned assignments.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from qit_solver.adapter import CPSATSolverAdapter
from qit_solver.api import app
from qit_solver.cli import main as cli_main
from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.cp_sat import is_ortools_available, solve_cp_sat
from qit_solver.exceptions import InfeasibleAllocationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import NO_PROOF, PROVEN_OPTIMAL, proof_status
from qit_solver.service import CandidateAssignment, solve, solve_competition
from qit_solver.validator import validate_candidate_solution


def _make_sample_ra_problem(problem_id: str = "ra_sample_18a") -> dict:
    return {
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2", "T3"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {
            "T1": {"R1": 3.0, "R2": 1.0, "DROP": 10.0},
            "T2": {"R1": 2.0, "R2": 4.0, "DROP": 10.0},
            "T3": {"R1": 1.0, "R2": 5.0, "DROP": 10.0},
        },
        "task_eligibility": {
            "T1": ["R1", "R2", "DROP"],
            "T2": ["R1", "R2", "DROP"],
            "T3": ["R1", "R2", "DROP"],
        },
        "drop_enabled": True,
        "drop_option": "DROP",
    }


def _make_infeasible_problem(problem_id: str = "ra_infeasible_18a") -> dict:
    return {
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 5},
        "cost_matrix": {
            "T1": {"R1": 1.0, "R2": 10.0},
            "T2": {"R1": 2.0, "R2": 10.0},
        },
        "task_eligibility": {
            "T1": ["R1"],
            "T2": ["R1"],
        },
        "drop_enabled": False,
    }


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


# Scenario 1: API explicit CP-SAT solve succeeds
def test_scenario_01_api_explicit_cp_sat(client):
    prob_dict = _make_sample_ra_problem("api_cp_sat_explicit")
    payload = {
        "problem": prob_dict,
        "solver": "cp_sat",
        "cp_sat": {"time_limit": 5.0, "num_workers": 1, "random_seed": 42},
        "include_evidence": True,
    }
    response = client.post("/v1/solve", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["solver_id"] == "cp_sat"
    assert data["selected_solver"] == "cp_sat"
    assert data["solver_status"] == "OPTIMAL"
    assert data["validation_status"] == "VALID"
    assert data["is_feasible"] is True
    assert "evidence" in data
    assert data["evidence"]["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"
    assert data["evidence"]["proof_status"] == "PROVEN_OPTIMAL"
    assert data["evidence"]["best_objective_bound"] == data["recalculated_objective"]


# Scenario 2: API auto selection routes supported problems to CP-SAT
def test_scenario_02_api_auto_selection_routes_to_cp_sat(client):
    prob_dict = _make_sample_ra_problem("api_cp_sat_auto")
    payload = {
        "problem": prob_dict,
        "solver": "auto",
        "include_evidence": True,
    }
    response = client.post("/v1/solve", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["selected_solver"] == "cp_sat"
    assert data["solver_id"] == "cp_sat"
    assert data["solver_status"] == "OPTIMAL"
    assert data["validation_status"] == "VALID"


# Scenario 3: CLI explicit CP-SAT solve succeeds
def test_scenario_03_cli_explicit_cp_sat(tmp_path, capsys):
    prob_dict = _make_sample_ra_problem("cli_cp_sat")
    problem_file = tmp_path / "problem.json"
    problem_file.write_text(json.dumps(prob_dict))

    exit_code = cli_main(["solve", str(problem_file), "--solver", "cp_sat"])
    assert exit_code == 0
    captured = capsys.readouterr()
    res = json.loads(captured.out)
    assert res["solver_id"] == "cp_sat"
    assert res["selected_solver"] == "cp_sat"
    assert res["solver_status"] == "OPTIMAL"
    assert res["validation_status"] == "VALID"
    assert res["assignment"] == {"T1": "R2", "T2": "R1", "T3": "R1"}


# Scenario 4: CLI CP-SAT flags reach the adapter
def test_scenario_04_cli_flags_forwarded(tmp_path, capsys):
    prob_dict = _make_sample_ra_problem("cli_flags")
    problem_file = tmp_path / "problem_flags.json"
    problem_file.write_text(json.dumps(prob_dict))

    exit_code = cli_main([
        "solve",
        str(problem_file),
        "--solver", "cp_sat",
        "--cp-sat-time-limit", "7.5",
        "--cp-sat-workers", "2",
        "--cp-sat-seed", "123",
    ])
    assert exit_code == 0
    captured = capsys.readouterr()
    res = json.loads(captured.out)
    meta = res["metadata"]
    assert meta["time_limit"] == 7.5
    assert meta["worker_count"] == 2
    assert meta["deterministic_seed"] == 123


# Scenario 5: Web UI includes CP-SAT in both selectors
def test_scenario_05_web_ui_includes_cp_sat():
    index_html = Path("qit_solver/web/index.html").read_text(encoding="utf-8")
    assert '<select id="solver">' in index_html
    assert '<option value="cp_sat">CP-SAT</option>' in index_html
    assert '<select id="json-solver">' in index_html
    assert '<option value="cp_sat">CP-SAT</option>' in index_html

    app_js = Path("qit_solver/web/app.js").read_text(encoding="utf-8")
    assert "cp_sat:" in app_js

    json_solve_js = Path("qit_solver/web/json_solve.js").read_text(encoding="utf-8")
    assert "'cp_sat'" in json_solve_js
    assert "VALIDATED_FEASIBLE_CP_SAT" in json_solve_js


# Scenario 6: Certified optimum is correctly represented in evidence
def test_scenario_06_certified_optimum_representation():
    prob_dict = _make_sample_ra_problem("proof_rep")
    prob = parse_problem_dict(prob_dict)
    res = solve(prob, solver_id="cp_sat")

    report = res.validation_report
    proof = proof_status(prob, res, report)
    assert proof == PROVEN_OPTIMAL
    assert res.metadata["best_objective_bound"] == res.recalculated_objective
    assert res.metadata["optimality_gap"] == 0.0
    assert res.metadata["is_optimal"] is True


# Scenario 7: FEASIBLE is never mislabeled OPTIMAL
def test_scenario_07_feasible_never_mislabeled_optimal():
    prob_dict = _make_sample_ra_problem("feasible_not_optimal")
    prob = parse_problem_dict(prob_dict)

    cand_feasible = CandidateAssignment(
        assignment={"T1": "R2", "T2": "R1", "T3": "R1"},
        solver_reported_objective=4.0,
        solver_id="cp_sat",
        solver_status="FEASIBLE",
        metadata={
            "solver_id": "cp_sat",
            "solver_status": "FEASIBLE",
            "is_optimal": False,
            "proven_optimality_status": "NOT_PROVEN",
            "best_objective_bound": 2.0,
            "optimality_gap": 2.0,
            "candidate_source": "solver_execution",
        },
    )

    with patch.object(CPSATSolverAdapter, "solve", return_value=cand_feasible):
        res = solve(prob, solver_id="cp_sat")

    assert res.solver_status == "FEASIBLE"
    assert res.metadata["is_optimal"] is False
    assert res.metadata["proven_optimality_status"] == "NOT_PROVEN"
    assert res.metadata["best_objective_bound"] == 2.0
    assert res.metadata["optimality_gap"] == 2.0

    # Verify proof_status refuses to certify optimality
    proof = proof_status(prob, res, res.validation_report)
    assert proof == NO_PROOF


# Scenario 8: INFEASIBLE returns a valid structured outcome
def test_scenario_08_infeasible_structured_outcome(client):
    inf_dict = _make_infeasible_problem("infeasible_test")

    # Service call raises InfeasibleAllocationError
    prob = parse_problem_dict(inf_dict)
    with pytest.raises(InfeasibleAllocationError, match="mathematically infeasible|proved infeasible"):
        solve(prob, solver_id="cp_sat")

    # HTTP API returns structured 422 NO_FEASIBLE_ALLOCATION
    response = client.post("/v1/solve", json={"problem": inf_dict, "solver": "cp_sat"})
    assert response.status_code == 422
    err = response.json()["error"]
    assert err["code"] == "NO_FEASIBLE_ALLOCATION"


# Scenario 9: UNKNOWN without an assignment does not trigger solution validation
def test_scenario_09_unknown_does_not_trigger_solution_validation():
    prob_dict = _make_sample_ra_problem("unknown_handling")
    prob = parse_problem_dict(prob_dict)

    cand_unknown = CandidateAssignment(
        assignment=None,
        solver_reported_objective=None,
        solver_id="cp_sat",
        solver_status="UNKNOWN",
        metadata={
            "solver_id": "cp_sat",
            "solver_status": "UNKNOWN",
            "is_optimal": False,
            "proven_optimality_status": "NOT_PROVEN",
            "best_objective_bound": None,
        },
    )

    with patch.object(CPSATSolverAdapter, "solve", return_value=cand_unknown):
        with pytest.raises(SolverExecutionError) as exc_info:
            solve(prob, solver_id="cp_sat")

    msg = str(exc_info.value)
    assert "SOLVER_UNKNOWN" in msg
    assert "SolutionValidationError" not in type(exc_info.value).__name__


# Scenario 10: Invalid configuration is rejected
def test_scenario_10_invalid_configuration_rejected(client):
    prob_dict = _make_sample_ra_problem("invalid_cfg")

    # Negative time limit
    with pytest.raises(SolverExecutionError, match="Must be a positive finite number"):
        solve(parse_problem_dict(prob_dict), solver_id="cp_sat", cp_sat_config={"time_limit": -1.0})

    # Zero workers
    with pytest.raises(SolverExecutionError, match="Must be an integer >= 1"):
        solve(parse_problem_dict(prob_dict), solver_id="cp_sat", cp_sat_config={"num_workers": 0})

    # Negative seed
    with pytest.raises(SolverExecutionError, match="Must be a non-negative integer"):
        solve(parse_problem_dict(prob_dict), solver_id="cp_sat", cp_sat_config={"random_seed": -5})

    # HTTP API rejects unknown keys in cp_sat config
    res_bad_key = client.post("/v1/solve", json={
        "problem": prob_dict,
        "solver": "cp_sat",
        "cp_sat": {"invalid_flag": True},
    })
    assert res_bad_key.status_code == 400
    assert res_bad_key.json()["error"]["code"] == "INVALID_REQUEST"

    # HTTP API rejects cp_sat config with mismatched solver
    res_mismatch = client.post("/v1/solve", json={
        "problem": prob_dict,
        "solver": "classical_heuristic",
        "cp_sat": {"time_limit": 5.0},
    })
    assert res_mismatch.status_code == 400
    assert res_mismatch.json()["error"]["code"] == "INVALID_REQUEST"


# Scenario 11: Existing solver modes continue working
def test_scenario_11_existing_solver_modes_continue_working():
    prob_dict = _make_sample_ra_problem("existing_solvers")
    prob = parse_problem_dict(prob_dict)

    # exact_reference
    res_exact = solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID)
    assert res_exact.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert res_exact.validation_status == "VALID"
    assert proof_status(prob, res_exact, res_exact.validation_report) == PROVEN_OPTIMAL

    # classical_heuristic
    res_heur = solve(prob, solver_id=CLASSICAL_HEURISTIC_SOLVER_ID)
    assert res_heur.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert res_heur.validation_status == "VALID"
    assert proof_status(prob, res_heur, res_heur.validation_report) == NO_PROOF

    # quantum_local
    res_quantum = solve(prob, solver_id=QUANTUM_LOCAL_SOLVER_ID)
    assert res_quantum.solver_id == QUANTUM_LOCAL_SOLVER_ID
    assert res_quantum.validation_status == "VALID"
    assert proof_status(prob, res_quantum, res_quantum.validation_report) == NO_PROOF

    # cp_sat
    res_cpsat = solve(prob, solver_id=CP_SAT_SOLVER_ID)
    assert res_cpsat.solver_id == CP_SAT_SOLVER_ID
    assert res_cpsat.validation_status == "VALID"
    assert proof_status(prob, res_cpsat, res_cpsat.validation_report) == PROVEN_OPTIMAL

    # compare mode includes exact_reference and classical_heuristic
    comp_res = solve_competition(prob)
    solvers_executed = {c.solver_id for c in comp_res.candidates}
    assert EXACT_REFERENCE_SOLVER_ID in solvers_executed
    assert CLASSICAL_HEURISTIC_SOLVER_ID in solvers_executed


# Scenario 12: Independent validation confirms returned assignments
def test_scenario_12_independent_validation_confirms_assignments():
    prob_dict = _make_sample_ra_problem("validation_check")
    prob = parse_problem_dict(prob_dict)

    res = solve(prob, solver_id="cp_sat")
    assert res.validation_status == "VALID"
    assert res.objective_integrity_status == "MATCH"

    # Independently re-run validation on the extracted assignment
    cand = CandidateAssignment(
        assignment=res.assignment,
        solver_reported_objective=res.solver_reported_objective,
    )
    indep_report = validate_candidate_solution(prob, cand)
    assert indep_report.validation_status == "VALID"
    assert indep_report.is_feasible is True
    assert indep_report.is_structurally_valid is True
    assert indep_report.recalculated_objective == res.recalculated_objective
    assert indep_report.recalculated_objective == 4.0  # T1->R2(1.0) + T2->R1(2.0) + T3->R1(1.0) = 4.0
