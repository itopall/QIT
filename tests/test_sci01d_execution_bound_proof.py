"""SCI-01D: the optimality proof is bound to the in-process result object of a real exact execution.

Lifecycle scenarios R1-R8 (no global registry, no reconstruction from JSON/dict/metadata):
R1 fresh exact execution proves; the proof is hidden from JSON, repr and equality.
R2 JSON round-trip, dict copies and results rebuilt from serialized fields never prove.
R3 the outcome does not depend on what ran earlier in the process (no shared state).
R4 no capacity/eviction: a held proven result stays proven after many other executions.
R5 a genuine proof transplanted onto another solution or problem never proves.
R6 in-place mutation of a proven result's solution revokes the proof.
R7 copies inside the process keep the proof; serialization across processes is refused.
R8 the proof object cannot be minted, altered, duck-typed or carried by a non-service result type.
"""
import copy
import itertools
import json
import pickle
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import pytest

from qit_solver import benchmark, http_worker, optimality
from qit_solver.adapter import ExactReferenceAdapter
from qit_solver.decision import analyze
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, proof_status
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.scheduling_service import SchedulingResult
from qit_solver.service import SolverResult, solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples" / "resource_allocation_sample.json").read_text())
SCHED = json.loads((ROOT / "examples" / "parallel_machine_scheduling_sample.json").read_text())


def _report(problem, data):
    if problem.problem_type == "constrained_resource_allocation":
        return validate_candidate_solution(problem, CandidateAssignment(data["assignment"], data["objective_value"]))
    jobs = [ScheduledJob(**x) for x in data["solution"]]
    return validate_scheduling_candidate(problem, SchedulingCandidate(jobs, data["selected_solver"], reported_makespan=data["objective_value"]))


def _status(problem, result):
    return proof_status(problem, result, _report(problem, result.to_dict()))


def _exact(raw, mode="exact_reference"):
    problem = parse_problem_dict(raw)
    result = solve(problem, mode)
    assert result.execution_proof is not None and _status(problem, result) == PROVEN_OPTIMAL
    return problem, result


def _rebuild(result, data):
    """Construct a service result type from serialized fields only, the way an external consumer could."""
    names = [f.name for f in fields(type(result)) if f.name != "execution_proof"]
    values = {n: data.get(n) for n in names}
    if isinstance(result, SolverResult):
        values["validation_report"] = result.validation_report
    return type(result)(**values)


@pytest.mark.parametrize("raw,mode", [(RA, "exact_reference"), (RA, "auto"), (RA, "compare"),
                                      (SCHED, "exact_reference"), (SCHED, "auto"), (SCHED, "compare")])
def test_r1_fresh_exact_execution_proves_and_proof_stays_hidden(raw, mode):
    problem, result = _exact(raw, mode)
    data = result.to_dict()
    assert "execution_proof" not in json.dumps(data) and "winner_execution_proof" not in json.dumps(data)
    assert "execution_proof" not in repr(result)
    assert result == replace(result, execution_proof=None)
    assert analyze(problem, result)["optimality_status"] == "PROVEN_MODEL_OPTIMUM"


def test_r1_proof_field_defaults_to_empty():
    for cls in (SolverResult, SchedulingResult):
        field = next(f for f in fields(cls) if f.name == "execution_proof")
        assert field.default is None and field.repr is False and field.compare is False


@pytest.mark.parametrize("raw", [RA, SCHED])
def test_r2_json_round_trip_and_rebuilt_results_never_prove(raw):
    problem, result = _exact(raw)
    data = json.loads(json.dumps(result.to_dict()))
    assert proof_status(problem, data, _report(problem, data)) == "NONE"
    assert proof_status(problem, copy.deepcopy(result.to_dict()), _report(problem, data)) == "NONE"
    rebuilt = _rebuild(result, data)
    assert rebuilt == result and rebuilt.execution_proof is None
    assert _status(problem, rebuilt) == "NONE"
    assert analyze(problem, rebuilt)["optimality_status"] == "NOT_PROVEN"


def test_r3_no_process_wide_proof_state():
    for name in ("_TRUSTED_EXACT_EXECUTIONS", "_TRUSTED_LIMIT", "_TRUSTED_LOCK", "record_exact_execution"):
        assert not hasattr(optimality, name)


_ORDER_PROBE = """
import json, sys
sys.path.insert(0, {root!r})
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import proof_status
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
problem = parse_problem_dict(json.loads(open({path!r}).read()))
out = []
for step in {order!r}:
    exact = solve(problem, "exact_reference")
    # "replay" presents the serialized form of a real exact result; "exact" presents the result object.
    result = json.loads(json.dumps(exact.to_dict())) if step == "replay" else exact
    data = exact.to_dict()
    report = validate_candidate_solution(problem, CandidateAssignment(data["assignment"], data["objective_value"]))
    out.append(proof_status(problem, result, report))
print(json.dumps(out))
"""


@pytest.mark.parametrize("order", [["replay", "exact"], ["exact", "replay"], ["replay", "replay", "exact", "replay"]])
def test_r3_result_is_independent_of_execution_order(order):
    script = _ORDER_PROBE.format(root=str(ROOT), path=str(ROOT / "examples" / "resource_allocation_sample.json"), order=order)
    out = json.loads(subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True).stdout)
    assert out == [PROVEN_OPTIMAL if step == "exact" else "NONE" for step in order]


def test_r4_no_capacity_eviction():
    problem, result = _exact(RA)
    adapter = ExactReferenceAdapter()
    for i in range(4100):
        other = parse_problem_dict({**RA, "problem_id": f"sci01d-r4-{i}"})
        assert optimality._mint_exact_execution_proof(other, adapter, result.assignment) is not None
    solve(parse_problem_dict(SCHED), "exact_reference")
    assert _status(problem, result) == PROVEN_OPTIMAL


def _worst_ra(problem):
    rows = []
    for combo in itertools.product(*[sorted(problem.get_eligible_options(t)) for t in problem.tasks]):
        assignment = dict(zip(problem.tasks, combo))
        report = validate_candidate_solution(problem, CandidateAssignment(assignment))
        if report.is_feasible:
            rows.append((report.recalculated_objective, assignment))
    return max(rows, key=lambda r: r[0])


def test_r5_transplanted_proof_never_proves():
    ra, exact = _exact(RA)
    objective, worst = _worst_ra(ra)
    moved = replace(exact, assignment=worst, recalculated_objective=objective)
    assert _status(ra, moved) == "NONE"
    heuristic = solve(ra, "classical_heuristic")
    assert heuristic.execution_proof is None
    assert _status(ra, replace(heuristic, execution_proof=exact.execution_proof)) == "NONE"
    other = parse_problem_dict({**RA, "problem_id": "sci01d-r5-other"})
    same_solution = replace(solve(other, "exact_reference"), execution_proof=exact.execution_proof)
    assert _status(other, same_solution) == "NONE"

    sched, exact_s = _exact(SCHED)
    delayed = [{**x, "start_time": x["start_time"] + 100, "completion_time": x["completion_time"] + 100} for x in exact_s.solution]
    moved = replace(exact_s, solution=delayed, objective_value=max(x["completion_time"] for x in delayed))
    assert _status(sched, moved) == "NONE"
    # A scheduling proof is not accepted on an allocation result, and vice versa.
    assert _status(ra, replace(exact, execution_proof=exact_s.execution_proof)) == "NONE"


def test_r6_in_place_mutation_revokes_proof():
    ra, exact = _exact(RA)
    objective, worst = _worst_ra(ra)
    exact.assignment.clear()
    exact.assignment.update(worst)
    object.__setattr__(exact, "recalculated_objective", objective)
    assert _status(ra, exact) == "NONE"

    sched, exact_s = _exact(SCHED)
    exact_s.solution[0]["start_time"] += 100
    exact_s.solution[0]["completion_time"] += 100
    object.__setattr__(exact_s, "objective_value", max(x["completion_time"] for x in exact_s.solution))
    assert _status(sched, exact_s) == "NONE"


@pytest.mark.parametrize("raw", [RA, SCHED])
def test_r7_in_process_copies_keep_proof_but_serialization_is_refused(raw):
    problem, result = _exact(raw)
    for clone in (copy.copy(result), copy.deepcopy(result)):
        assert clone.execution_proof is result.execution_proof and _status(problem, clone) == PROVEN_OPTIMAL
    with pytest.raises(TypeError):
        pickle.dumps(result)
    with pytest.raises(TypeError):
        pickle.dumps(result.execution_proof)


def test_r8_proof_cannot_be_forged():
    ra, exact = _exact(RA)
    proof = exact.execution_proof
    proof_type = type(proof)
    with pytest.raises(TypeError):
        proof_type(object(), proof.problem_digest, proof.solution_digest)
    with pytest.raises(AttributeError):
        proof.solution_digest = "0" * 64
    with pytest.raises(AttributeError):
        del proof.problem_digest

    class Lookalike:
        problem_digest, solution_digest = proof.problem_digest, proof.solution_digest

    assert _status(ra, replace(exact, execution_proof=Lookalike())) == "NONE"
    assert _status(ra, replace(exact, execution_proof={"problem_digest": proof.problem_digest,
                                                        "solution_digest": proof.solution_digest})) == "NONE"
    assert _status(ra, replace(exact, execution_proof=None)) == "NONE"
    data = {**exact.to_dict(), "execution_proof": proof}
    assert proof_status(ra, data, _report(ra, data)) == "NONE"

    class Subclass(SolverResult):
        pass

    sub = Subclass(**{f.name: getattr(exact, f.name) for f in fields(SolverResult)})
    assert sub.execution_proof is proof and _status(ra, sub) == "NONE"


def test_r8_only_the_builtin_exact_adapter_type_mints():
    ra = parse_problem_dict(RA)

    class Sub(ExactReferenceAdapter):
        pass

    assignment = solve(ra, "exact_reference").assignment
    assert optimality._mint_exact_execution_proof(ra, Sub(), assignment) is None
    assert optimality._mint_exact_execution_proof(ra, object(), assignment) is None
    assert optimality._mint_exact_execution_proof(ra, ExactReferenceAdapter(), None) is None


@pytest.mark.parametrize("raw,solver", [(RA, "classical_heuristic"), (SCHED, "classical_heuristic"), (RA, "quantum_local")])
def test_heuristic_and_quantum_results_carry_no_proof(raw, solver):
    problem = parse_problem_dict(raw)
    result = solve(problem, solver, quantum_config={"seed": 11} if solver == "quantum_local" else None)
    assert result.execution_proof is None and _status(problem, result) == "NONE"


@pytest.mark.parametrize("raw", [RA, SCHED])
def test_http_output_is_json_and_carries_no_proof(raw):
    out = http_worker.run({"kind": "solve", "problem": raw, "solver": "exact_reference", "quantum": None, "evidence": True})
    text = json.dumps(out, allow_nan=False)
    assert "execution_proof" not in text and out["evidence"]["proof_status"] == PROVEN_OPTIMAL
    assert benchmark.evidence_class("exact_reference", {"status": "SUCCESS", "proof_status": out["evidence"]["proof_status"]}) == "VALIDATED_PROVEN_OPTIMAL"
