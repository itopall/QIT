"""Task 19 deterministic data and process isolation contracts."""
import json

from qit_solver.benchmark import SEED, datasets, run
from qit_solver.model import parse_problem_dict
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


def test_generated_datasets_have_explicit_feasibility_basis():
    first = list(datasets(SEED))
    second = list(datasets(SEED))
    assert first == second
    assert len(first) == 9
    for raw, expectation, witness in first:
        problem = parse_problem_dict(raw)
        assert problem.to_dict()["problem_id"] == raw["problem_id"]
        if witness:
            assert expectation == "FEASIBLE"
            assert validate_candidate_solution(problem, CandidateAssignment(witness)).is_feasible
        if expectation == "INFEASIBLE":
            assert not raw["drop_enabled"]
            assert len(raw["tasks"]) > raw["capacities"]["R000"]
            assert all(options == ["R000"] for options in raw["task_eligibility"].values())


def test_deadline_kills_worker_and_next_records_continue(tmp_path):
    payload = run(tmp_path, SEED, 3, 0.001, 2, 256)
    rows = payload["records"]
    assert len(rows) == 54
    assert any(row["status"] == "TIMEOUT" for row in rows)
    assert rows[-1]["dataset_id"].startswith("allocation-infeasible")
    assert json.loads((tmp_path / "task19_benchmark.json").read_text())["records"] == rows
