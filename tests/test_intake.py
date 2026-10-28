"""Adversarial intake and solver-boundary tests."""
import copy
import json
import math
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

from qit_solver import intake, solve_intake, solve, IntakeError, ResourceAllocationProblem, SchedulingProblem

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples/resource_allocation_intake.json").read_text())
SCHED = json.loads((ROOT / "examples/scheduling_intake.json").read_text())


def modeled(data, status="READY", classification=None, strict=False):
    result = intake(data, strict=strict)
    assert result.status == status, result.to_dict()
    if classification:
        assert result.classification == classification
    assert json.dumps(result.to_dict(), allow_nan=False)
    return result


@pytest.mark.parametrize("data,family", [(RA, "constrained_resource_allocation"), (SCHED, "parallel_machine_scheduling")])
def test_inferred_and_explicit(data, family):
    result = modeled(data, classification=family)
    assert result.classification_reasons and result.field_mappings
    declared = dict(data, problem_kind=family)
    assert modeled(declared, classification=family).canonical_problem == result.canonical_problem


def test_ambiguous_and_contradictory():
    both = dict(RA, operations=["X"], machines=["M"], durations={"X": {"M": 1}})
    modeled(both, "AMBIGUOUS", "AMBIGUOUS")
    with pytest.raises(IntakeError) as exc:
        solve_intake(both)
    assert exc.value.result.status == "AMBIGUOUS"
    modeled(dict(both, problem_kind="resource_allocation"), "INVALID")
    modeled(dict(RA, problem_kind="scheduling"), "INVALID")


@pytest.mark.parametrize("value", ["third_family", 3])
def test_unsupported_family(value):
    modeled(dict(RA, problem_kind=value), "UNSUPPORTED")


@pytest.mark.parametrize("data", [RA, SCHED])
def test_objectives(data):
    family = modeled(data).classification
    canonical = "total_cost" if family == "constrained_resource_allocation" else "makespan"
    assert modeled(dict(data, objective=canonical)).objective == canonical
    modeled(dict(data, objective="maximize_profit"), "UNSUPPORTED")
    modeled({k: v for k, v in data.items() if k != "objective"}, "NEEDS_CLARIFICATION")


@pytest.mark.parametrize("data,original,alias", [(RA, "items", "tasks"), (SCHED, "operations", "jobs"),
                                                   (RA, "costs", "cost_matrix"), (SCHED, "durations", "processing_times")])
def test_alias_collisions(data, original, alias):
    modeled(dict(data, **{alias: copy.deepcopy(data[original])}))
    modeled(dict(data, **{alias: ["wrong"] if isinstance(data[original], list) else {"wrong": {}}}), "INVALID")


def test_alias_collision_does_not_equate_bool_and_number():
    modeled(dict(RA, drop_enabled=0), "INVALID")


def test_missing_no_guess():
    ra = dict(RA)
    del ra["resource_limits"]
    result = modeled(ra, "NEEDS_CLARIFICATION")
    assert result.missing_fields == ["capacities"] and result.canonical_problem is None
    scheduling = dict(SCHED)
    del scheduling["durations"]
    result = modeled(scheduling, "NEEDS_CLARIFICATION")
    assert result.missing_fields == ["processing_times"] and result.canonical_problem is None


def test_unknown_and_strict():
    data = dict(RA, quantum="please", extra=42)
    result = modeled(data)
    assert result.unconsumed_fields == ["extra", "quantum"]
    assert len(result.warnings) == 2
    assert result.classification == "constrained_resource_allocation"
    modeled(data, "INVALID", strict=True)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True])
def test_canonical_numeric_validation(value):
    data = copy.deepcopy(SCHED)
    data["durations"]["A"]["M1"] = value
    result = modeled(data, "INVALID")
    assert "Canonical validation failed" in result.classification_reasons[-1]
    data = copy.deepcopy(RA)
    data["costs"]["A"]["R1"] = value
    modeled(data, "INVALID")


def test_malformed_eligibility():
    data = dict(SCHED, eligible_machines={"A": ["unknown"]})
    modeled(data, "INVALID")
    data = dict(RA, eligible_resources={"A": ["unknown"]})
    modeled(data, "INVALID")


def test_canonical_passthrough():
    for file, cls in [("resource_allocation_sample.json", ResourceAllocationProblem),
                      ("parallel_machine_scheduling_sample.json", SchedulingProblem)]:
        source = json.loads((ROOT / "examples" / file).read_text())
        result = modeled(source)
        assert isinstance(result.canonical_problem, cls)
        assert not result.unconsumed_fields
        assert result.normalized_input == source


def test_empty_and_malformed():
    modeled({}, "NEEDS_CLARIFICATION")
    for value in ([], None, "hello", 5):
        modeled(value, "INVALID")
    modeled({"objective": "arbitrary"}, "UNSUPPORTED")


def test_model_only_never_calls_solvers_and_solve_boundary():
    adapter_methods = ["qit_solver.adapter.ExactReferenceAdapter.solve",
                       "qit_solver.adapter.ClassicalHeuristicAdapter.solve",
                       "qit_solver.adapter.QuantumLocalAdapter.solve",
                       "qit_solver.scheduling.solve_scheduling_exact",
                       "qit_solver.scheduling.solve_scheduling_heuristic"]
    with ExitStack() as stack:
        spies = [stack.enter_context(patch(name, side_effect=AssertionError("adapter called")))
                 for name in adapter_methods]
        modeled(RA)
        modeled(SCHED)
        assert all(spy.call_count == 0 for spy in spies)
    with patch("qit_solver.service.solve", side_effect=AssertionError("solver called")) as solver:
        result = modeled(RA)
        assert isinstance(result.canonical_problem, ResourceAllocationProblem)
        solver.assert_not_called()
        with pytest.raises(AssertionError, match="solver called"):
            solve_intake(RA)
        assert isinstance(solver.call_args.args[0], ResourceAllocationProblem)
    with patch("qit_solver.service.solve", side_effect=AssertionError("solver called")) as solver:
        modeled(SCHED)
        solver.assert_not_called()
        with pytest.raises(AssertionError):
            solve_intake(SCHED)
        assert isinstance(solver.call_args.args[0], SchedulingProblem)


def test_quantum_is_never_classification_evidence():
    result = modeled(dict(SCHED, quantum="quantum_local"))
    assert result.classification == "parallel_machine_scheduling"
    assert result.unconsumed_fields == ["quantum"]
    with pytest.raises(Exception):
        solve_intake(SCHED, solver_id="quantum_local")


@pytest.mark.parametrize("data", [RA, SCHED])
def test_end_to_end_and_equivalence(data):
    normalized = modeled(data).canonical_problem
    if data is RA:
        canonical = ResourceAllocationProblem(
            problem_id="allocation-intake-sample", problem_type="constrained_resource_allocation",
            tasks=["A", "B"], resources=["R1", "R2"],
            capacities={"R1": 1, "R2": 1},
            cost_matrix={"A": {"R1": 1, "R2": 4}, "B": {"R1": 3, "R2": 2}},
            task_eligibility={"A": ["R1", "R2", "DROP"], "B": ["R1", "R2", "DROP"]},
            drop_enabled=True, drop_penalties={"A": 10, "B": 10})
    else:
        canonical = SchedulingProblem(
            problem_id="scheduling-intake-sample", problem_type="parallel_machine_scheduling",
            jobs=["A", "B"], machines=["M1", "M2"],
            processing_times={"A": {"M1": 2, "M2": 4}, "B": {"M1": 3, "M2": 1}},
            job_eligibility={"A": ["M1", "M2"], "B": ["M1", "M2"]},
            release_times={"A": 0, "B": 0}, due_dates={"A": 5, "B": 5})
    assert normalized == canonical
    direct = solve(canonical, solver_id="exact_reference")
    via = solve_intake(data, solver_id="exact_reference")
    assert direct.validation_status == via.validation_status == "VALID"
    assert direct.to_dict()["objective_value"] == via.to_dict()["objective_value"]
    # A canonical serialization and reconstruction retains the same objective semantics.
    if isinstance(canonical, ResourceAllocationProblem):
        rebuilt = ResourceAllocationProblem(**canonical.to_dict())
    else:
        rebuilt = SchedulingProblem(**canonical.to_dict())
    assert rebuilt == canonical
    assert solve(rebuilt, solver_id="exact_reference").to_dict()["objective_value"] == via.to_dict()["objective_value"]


@pytest.mark.parametrize("command,file", [("model", "resource_allocation_intake.json"),
                                         ("model", "scheduling_intake.json"),
                                         ("solve-intake", "resource_allocation_intake.json"),
                                         ("solve-intake", "scheduling_intake.json")])
def test_cli(command, file):
    run = subprocess.run([sys.executable, "-m", "qit_solver", command, str(ROOT / "examples" / file)],
                         cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    output = json.loads(run.stdout)
    assert output["status"] == "READY" if command == "model" else output["validation_status"] == "VALID"


def test_p1_fields_strict_and_passthrough():
    p1_data = dict(
        RA,
        required_skills={"A": ["python", "ml"], "B": ["sql"]},
        available_skills={"R1": ["python", "ml"], "R2": ["sql", "java"]},
        task_workload={"A": 3, "B": 2},
        min_workload={"R1": 1, "R2": 0},
        max_workload={"R1": 5, "R2": 4},
    )
    res_strict = modeled(p1_data, status="READY", classification="constrained_resource_allocation", strict=True)
    assert not res_strict.unconsumed_fields
    prob = res_strict.canonical_problem
    assert isinstance(prob, ResourceAllocationProblem)
    assert prob.required_skills == {"A": ["python", "ml"], "B": ["sql"]}
    assert prob.available_skills == {"R1": ["python", "ml"], "R2": ["sql", "java"]}
    assert prob.task_workload == {"A": 3, "B": 2}
    assert prob.min_workload == {"R1": 1, "R2": 0}
    assert prob.max_workload == {"R1": 5, "R2": 4}

    # Canonical to_dict() passthrough with strict=True
    canonical_dict = prob.to_dict()
    res_passthrough = modeled(canonical_dict, status="READY", strict=True)
    assert res_passthrough.canonical_problem == prob
    assert res_passthrough.normalized_input == canonical_dict


@pytest.mark.parametrize(
    "alias_key,canonical_key,val,conflict_val",
    [
        ("task_skills", "required_skills", {"A": ["python"], "B": []}, {"A": ["java"], "B": []}),
        ("resource_skills", "available_skills", {"R1": ["python"], "R2": []}, {"R1": ["go"], "R2": []}),
        ("skills", "available_skills", {"R1": ["python"], "R2": []}, {"R1": ["go"], "R2": []}),
        ("task_workloads", "task_workload", {"A": 2, "B": 3}, {"A": 9, "B": 3}),
        ("workload", "task_workload", {"A": 2, "B": 3}, {"A": 9, "B": 3}),
        ("workloads", "task_workload", {"A": 2, "B": 3}, {"A": 9, "B": 3}),
        ("min_workloads", "min_workload", {"R1": 1, "R2": 0}, {"R1": 2, "R2": 0}),
        ("resource_min_workload", "min_workload", {"R1": 1, "R2": 0}, {"R1": 2, "R2": 0}),
        ("resource_min_workloads", "min_workload", {"R1": 1, "R2": 0}, {"R1": 2, "R2": 0}),
        ("max_workloads", "max_workload", {"R1": 5, "R2": 4}, {"R1": 3, "R2": 4}),
        ("resource_max_workload", "max_workload", {"R1": 5, "R2": 4}, {"R1": 3, "R2": 4}),
        ("resource_max_workloads", "max_workload", {"R1": 5, "R2": 4}, {"R1": 3, "R2": 4}),
    ],
)
def test_p1_field_aliases_and_collisions(alias_key, canonical_key, val, conflict_val):
    aliased = dict(RA, **{alias_key: copy.deepcopy(val)})
    res = modeled(aliased, status="READY", strict=True)
    assert getattr(res.canonical_problem, canonical_key) == val
    assert {"from": alias_key, "to": canonical_key} in res.field_mappings

    # Matching alias and canonical value succeeds
    both_same = dict(RA, **{alias_key: copy.deepcopy(val), canonical_key: copy.deepcopy(val)})
    modeled(both_same, status="READY", strict=True)

    # Conflicting alias and canonical value fails closed
    both_conflict = dict(RA, **{alias_key: copy.deepcopy(val), canonical_key: copy.deepcopy(conflict_val)})
    modeled(both_conflict, status="INVALID", strict=True)
