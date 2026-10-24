"""SCI-01: optimality scope (M-3) and one shared PROVEN_OPTIMAL rule (L-3)."""
import copy
import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from qit_solver import benchmark, http_worker
from qit_solver.decision import analyze, solve_and_analyze
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples" / "resource_allocation_sample.json").read_text())
SCHED = json.loads((ROOT / "examples" / "parallel_machine_scheduling_sample.json").read_text())
SCHED_NO_DUE = {k: v for k, v in SCHED.items() if k != "due_dates"}
QUANTUM = {"seed": 11}


def _http(raw, solver):
    quantum = QUANTUM if solver == "quantum_local" else None
    return http_worker.run({"kind": "solve", "problem": raw, "solver": solver, "quantum": quantum, "evidence": True})["evidence"]


def _bench(raw, solver, monkeypatch, capsys):
    request = {"problem": raw, "solver": solver}
    if solver == "quantum_local":
        request["seed"] = QUANTUM["seed"]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request)))
    benchmark.worker()
    return json.loads(capsys.readouterr().out)


def _report(problem, data):
    if problem.problem_type == "constrained_resource_allocation":
        return validate_candidate_solution(problem, CandidateAssignment(data["assignment"], data["objective_value"]))
    jobs = [ScheduledJob(**x) for x in data["solution"]]
    return validate_scheduling_candidate(problem, SchedulingCandidate(jobs, data["selected_solver"], reported_makespan=data["objective_value"]))


def test_exact_scheduling_with_due_dates_states_scope_everywhere():
    problem = parse_problem_dict(SCHED)
    analysis = solve_and_analyze(problem, "exact_reference")["analysis"]
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    scope = analysis["optimality_scope"]
    assert scope["objective"] == "makespan" and scope["not_enforced_input_fields"] == ["due_dates"]
    assert "due_dates" not in scope["enforced_constraints"]
    assert scope["statement_tr"] in analysis["summary"] and "due_dates" in scope["statement"]
    evidence = _http(SCHED, "exact_reference")
    assert evidence["proof_status"] == PROVEN_OPTIMAL and evidence["optimality_scope"] == scope


def test_due_dates_do_not_change_the_optimized_problem():
    with_due = solve(parse_problem_dict(SCHED), "exact_reference").to_dict()
    without = solve(parse_problem_dict(SCHED_NO_DUE), "exact_reference").to_dict()
    assert with_due["objective_value"] == without["objective_value"]
    assert with_due["solution"] == without["solution"]


def test_exact_scheduling_without_due_dates_keeps_proof_without_due_date_note():
    problem = parse_problem_dict(SCHED_NO_DUE)
    analysis = solve_and_analyze(problem, "exact_reference")["analysis"]
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    assert analysis["optimality_scope"]["not_enforced_input_fields"] == []
    assert not any("due_dates" in s for s in analysis["summary"])
    assert _http(SCHED_NO_DUE, "exact_reference")["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"


def test_exact_resource_allocation_keeps_proof():
    problem = parse_problem_dict(RA)
    analysis = solve_and_analyze(problem, "exact_reference")["analysis"]
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM" and analysis["objective_value"] == 14.0
    assert analysis["optimality_scope"]["objective"] == "total_cost"
    assert _http(RA, "exact_reference")["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"


@pytest.mark.parametrize("raw,solver", [(RA, "classical_heuristic"), (SCHED, "classical_heuristic"), (RA, "quantum_local")])
def test_heuristic_and_quantum_never_prove(raw, solver, monkeypatch, capsys):
    problem = parse_problem_dict(raw)
    result = solve(problem, solver, quantum_config=QUANTUM if solver == "quantum_local" else None)
    assert analyze(problem, result)["optimality_status"] == "NOT_PROVEN"
    assert _http(raw, solver)["proof_status"] == "NONE"
    assert _bench(raw, solver, monkeypatch, capsys)["proof_status"] == "NONE"


def test_evidence_class_never_upgrades_non_exact_rows():
    for solver in ("quantum_local", "classical_heuristic"):
        assert benchmark.evidence_class(solver, {"status": "SUCCESS", "proof_status": PROVEN_OPTIMAL}) != "VALIDATED_PROVEN_OPTIMAL"


def _proven_pair(raw):
    problem = parse_problem_dict(raw)
    result = solve(problem, "exact_reference")
    report = _report(problem, result.to_dict())
    assert proof_status(problem, result, report) == PROVEN_OPTIMAL
    return problem, result, report


def _set(result, **changes):
    """dataclasses.replace keeps the genuine execution proof, so only the metadata checks can reject."""
    if "selected_solver" in changes and not hasattr(result, "selected_solver"):
        changes["solver_id"] = changes.pop("selected_solver")
    return replace(result, **changes)


def _meta(result, **changes):
    metadata = {**result.metadata, **changes}
    return replace(result, metadata={k: v for k, v in metadata.items() if v is not None})


def _status(result, value):
    """RA carries solver_status as a field and in metadata; scheduling only in metadata."""
    if hasattr(result, "solver_status"):
        result = replace(result, solver_status=value)
    return _meta(result, solver_status=value)


@pytest.mark.parametrize("raw", [RA, SCHED])
@pytest.mark.parametrize("mutate", [
    lambda r: _set(r, selected_solver="classical_heuristic"),
    lambda r: _meta(r, selected_solver="quantum_local"),
    lambda r: _meta(r, method=None),
    lambda r: _meta(r, method="deterministic_multi_start_local_search"),
    lambda r: _meta(r, candidate_source=None),
    lambda r: _meta(r, candidate_source="injected_candidate"),
    lambda r: _status(r, None),
    lambda r: _meta(r, solver_status="SUCCESS"),
    lambda r: _status(r, "SUCCESS"),
    lambda r: _set(r, problem_id="other"),
    lambda r: _set(r, validation_status="INVALID"),
    lambda r: _set(r, metadata=None),
], ids=["selected", "identity-conflict", "no-method", "heuristic-method", "no-source", "injected-source",
        "no-status", "meta-status-conflict", "status-success", "problem-mismatch", "invalid", "no-metadata"])
def test_contradictory_or_missing_metadata_never_proves(raw, mutate):
    problem, result, report = _proven_pair(raw)
    mutated = mutate(copy.deepcopy(result))
    assert mutated.execution_proof is result.execution_proof
    assert proof_status(problem, mutated, report) == "NONE"


@pytest.mark.parametrize("raw", [RA, SCHED])
def test_failed_or_unreported_revalidation_never_proves(raw):
    problem, result, report = _proven_pair(raw)
    assert proof_status(problem, result, replace(report, objective_integrity_status="NOT_REPORTED")) == "NONE"
    assert proof_status(problem, result, replace(report, validation_status="INVALID")) == "NONE"
    assert proof_status(problem, result, None) == "NONE"


def test_injected_exact_candidates_cannot_forge_proof():
    ra = parse_problem_dict(RA)
    honest = solve(ra, "exact_reference")
    forged = CandidateAssignment(honest.assignment, honest.recalculated_objective, "exact_reference", "OPTIMAL",
                                 {"method": "exhaustive_enumeration", "candidate_source": "solver_execution"})
    result = solve(ra, "exact_reference", candidate=forged)
    assert result.metadata["candidate_source"] == "injected_candidate"
    assert analyze(ra, result)["optimality_status"] == "NOT_PROVEN"
    assert http_worker._evidence(ra, result, _report(ra, result.to_dict()), 0.0)["proof_status"] == "NONE"

    sched = parse_problem_dict(SCHED)
    best = solve(sched, "exact_reference").to_dict()
    jobs = [ScheduledJob(**x) for x in best["solution"]]
    candidate = SchedulingCandidate(jobs, "exact_reference", "OPTIMAL", best["objective_value"],
                                    {"method": "exhaustive_order_and_machine_enumeration", "search_complete": True,
                                     "candidate_source": "solver_execution"})
    result = solve(sched, "exact_reference", candidate=candidate)
    assert result.metadata["candidate_source"] == "injected_candidate"
    assert analyze(sched, result)["optimality_status"] == "NOT_PROVEN"


@pytest.mark.parametrize("raw,solver", [(RA, "exact_reference"), (SCHED, "exact_reference"), (SCHED_NO_DUE, "exact_reference"),
                                        (RA, "classical_heuristic"), (SCHED, "classical_heuristic"), (RA, "quantum_local")])
def test_benchmark_http_and_decision_agree(raw, solver, monkeypatch, capsys):
    problem = parse_problem_dict(raw)
    result = solve(problem, solver, quantum_config=QUANTUM if solver == "quantum_local" else None)
    decision = analyze(problem, result)["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    http = _http(raw, solver)["proof_status"] == PROVEN_OPTIMAL
    bench = _bench(raw, solver, monkeypatch, capsys)["proof_status"] == PROVEN_OPTIMAL
    assert decision == http == bench == (solver == "exact_reference")


def test_scope_is_rendered_by_web():
    assert optimality_scope(parse_problem_dict(SCHED))["not_enforced_input_fields"] == ["due_dates"]
    web = ROOT / "qit_solver" / "web"
    assert "optimality_scope" in (web / "app.js").read_text()
    assert "optimality_scope" in (web / "json_solve.js").read_text()
    assert "yalnızca bilgi amaçlıdır" in (web / "production_import.js").read_text()
