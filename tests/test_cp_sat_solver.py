"""Targeted test suite for QIT CP-SAT Resource Allocation Solver Adapter.

Covers TASK_OPT_13B requirements:
1. Small instances with known exact optima
2. Eligibility constraints
3. Resource capacity constraints
4. DROP assignments
5. Infeasible cases where DROP is unavailable
6. Deterministic repeatability
7. Timeout behavior
8. FEASIBLE versus OPTIMAL status (never label FEASIBLE as OPTIMAL)
9. Objective and bound consistency
10. Independent validation and falsification rejection
11. Exact integer scaling verification vs explicit failure on unrepresentable costs
12. Solver integration and defaults preservation
"""

from __future__ import annotations

import math
from unittest.mock import MagicMock, patch
import pytest

from qit_solver.adapter import CPSATSolverAdapter, ExactReferenceAdapter
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.cp_sat import (
    _get_cp_model,
    build_cp_sat_model,
    compute_exact_integer_scaling,
    solve_cp_sat,
)

cp_model = _get_cp_model()
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import parse_problem_dict
from qit_solver.registry import (
    SolverRegistry,
    create_default_registry,
    register_cp_sat_solver,
)
from qit_solver.service import solve
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)


def make_sample_problem(problem_id="prob_sample_01"):
    return parse_problem_dict({
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 3.0, "R2": 5.0, "DROP": 10.0},
            "T1": {"R1": 2.0, "R2": 1.0, "DROP": 10.0},
            "T2": {"R1": 4.0, "R2": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
        "drop_option": "DROP",
    })


# 1. Small instances with known exact optima
def test_small_instances_with_known_exact_optima():
    prob = make_sample_problem("prob_known_optima")
    exact_res = solve_exact_reference(prob)
    cpsat_res = solve_cp_sat(prob)

    assert cpsat_res.solver_status == "OPTIMAL"
    assert cpsat_res.metadata["proven_optimality_status"] == "PROVEN_OPTIMAL"
    assert cpsat_res.metadata["is_optimal"] is True
    assert math.isclose(
        cpsat_res.solver_reported_objective,
        exact_res.solver_reported_objective,
        abs_tol=1e-12,
    )
    assert cpsat_res.metadata["validated_objective"] == exact_res.solver_reported_objective
    assert cpsat_res.metadata["best_objective_bound"] == cpsat_res.metadata["validated_objective"]
    assert cpsat_res.metadata["optimality_gap"] == 0.0


# 2. Eligibility constraints
def test_eligibility_constraints():
    # T0 only eligible for R1 or DROP; T1 only eligible for R2 or DROP
    prob = parse_problem_dict({
        "problem_id": "test_eligibility",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 10.0, "R2": 1.0, "DROP": 20.0},
            "T1": {"R1": 1.0, "R2": 10.0, "DROP": 20.0},
        },
        "task_eligibility": {
            "T0": ["R1", "DROP"],
            "T1": ["R2", "DROP"],
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    # Even though R2 is cheaper for T0, T0 is not eligible for R2.
    assert res.assignment["T0"] == "R1"
    assert res.assignment["T1"] == "R2"
    assert res.solver_reported_objective == 20.0


# 3. Resource capacity constraints
def test_resource_capacity_constraints():
    # 3 tasks wanting R1, but R1 capacity is 1, R2 capacity is 1. One must drop or use R2.
    prob = parse_problem_dict({
        "problem_id": "test_capacity",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 2.0, "R2": 8.0, "DROP": 20.0},
            "T1": {"R1": 7.0, "R2": 1.0, "DROP": 20.0},
            "T2": {"R1": 10.0, "R2": 10.0, "DROP": 12.0},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    usage = {r: 0 for r in prob.resources}
    for opt in res.assignment.values():
        if opt in usage:
            usage[opt] += 1
    assert usage["R1"] <= prob.capacities["R1"]
    assert usage["R2"] <= prob.capacities["R2"]
    assert res.assignment == {"T0": "R1", "T1": "R2", "T2": "DROP"}
    assert res.solver_reported_objective == 15.0


# 4. DROP assignments
def test_drop_assignments():
    # All resource capacities 0: all tasks MUST drop
    prob = parse_problem_dict({
        "problem_id": "test_all_drop",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1"],
        "capacities": {"R1": 0},
        "cost_matrix": {
            "T0": {"R1": 1.0, "DROP": 5.0},
            "T1": {"R1": 1.0, "DROP": 8.0},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    assert res.assignment == {"T0": "DROP", "T1": "DROP"}
    assert res.solver_reported_objective == 13.0


# 5. Infeasible cases where DROP is unavailable
def test_infeasible_cases_where_drop_is_unavailable():
    # DROP disabled, total capacity is sufficient overall (6 >= 2),
    # but tasks only eligible for R1 whose capacity is 1.
    prob = parse_problem_dict({
        "problem_id": "test_infeasible_no_drop",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 5},
        "cost_matrix": {"T1": {"R1": 1.0}, "T2": {"R1": 1.0}},
        "task_eligibility": {"T1": ["R1"], "T2": ["R1"]},
        "drop_enabled": False,
    })

    # Default raise_on_infeasible=True
    with pytest.raises(InfeasibleAllocationError, match="CP-SAT proved problem 'test_infeasible_no_drop' is mathematically infeasible"):
        solve_cp_sat(prob)

    # Opt-out raise_on_infeasible=False
    res = solve_cp_sat(prob, config={"raise_on_infeasible": False})
    assert res.solver_status == "INFEASIBLE"
    assert res.metadata["proven_optimality_status"] == "PROVEN_INFEASIBLE"
    assert res.metadata["is_optimal"] is False
    assert res.assignment in ({}, None)
    assert "failure_diagnostics" in res.metadata

    # Integrated service call raises InfeasibleAllocationError
    with pytest.raises(InfeasibleAllocationError):
        solve(prob, solver_id="cp_sat")


# 6. Deterministic repeatability
def test_deterministic_repeatability():
    # Multi-solution tie instance
    prob = parse_problem_dict({
        "problem_id": "test_ties",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
            "T1": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    })
    first_res = solve_cp_sat(prob, config={"seed": 42, "num_workers": 1})
    for _ in range(10):
        rep = solve_cp_sat(prob, config={"seed": 42, "num_workers": 1})
        assert rep.assignment == first_res.assignment
        assert rep.solver_reported_objective == first_res.solver_reported_objective


# 7. Timeout behavior
def test_timeout_behavior():
    # Run with tiny time limit
    prob = make_sample_problem("test_timeout")
    res = solve_cp_sat(prob, config={"time_limit": 1e-6, "raise_on_infeasible": False})
    # Must terminate cleanly and report valid telemetry
    assert res.solver_status in ("OPTIMAL", "FEASIBLE", "UNKNOWN", "TIMEOUT")
    assert res.metadata["time_limit"] == 1e-6
    assert res.metadata["wall_clock_runtime"] >= 0.0


# 8. FEASIBLE versus OPTIMAL status
def test_feasible_versus_optimal_status():
    prob = make_sample_problem("test_feasible_mock")

    # Mock CP-SAT solver returning FEASIBLE
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.FEASIBLE), \
         patch.object(cp_model.CpSolver, "ObjectiveValue", return_value=14.0), \
         patch.object(cp_model.CpSolver, "BestObjectiveBound", return_value=10.0), \
         patch.object(cp_model.CpSolver, "BooleanValue") as mock_bool:
        
        # Give a valid feasible assignment: T0->R1, T1->R2, T2->DROP (cost 3 + 1 + 10 = 14)
        mock_bool.side_effect = lambda var: any(
            var.Name() == f"x_{t}_{o}" for t, o in [("T0", "R1"), ("T1", "R2"), ("T2", "DROP")]
        )

        res = solve_cp_sat(prob)
        assert res.solver_status == "FEASIBLE"
        assert res.metadata["proven_optimality_status"] == "NOT_PROVEN"
        assert res.metadata["is_optimal"] is False
        assert res.metadata["best_objective_bound"] == 10.0
        assert res.metadata["optimality_gap"] == 4.0
        assert "unresolved_gap" in res.metadata["failure_diagnostics"]
        # MUST NEVER be labeled OPTIMAL
        assert res.metadata["proven_optimality_status"] != "PROVEN_OPTIMAL"
        assert res.solver_status != "OPTIMAL"


# 9. Objective and bound consistency
def test_objective_and_bound_consistency():
    prob = make_sample_problem("test_consistency")
    res = solve_cp_sat(prob)

    assert res.solver_status == "OPTIMAL"
    assert res.metadata["proven_optimality_status"] == "PROVEN_OPTIMAL"
    assert res.metadata["validated_objective"] == res.metadata["best_objective_bound"]
    assert res.metadata["optimality_gap"] == 0.0
    assert res.solver_reported_objective == res.metadata["validated_objective"]


# 10. Independent validation and falsification rejection
def test_independent_validation_and_falsification_rejection():
    prob = make_sample_problem("test_validation_rejection")

    # If solver were to return an objective that does not match recalculated cost:
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.OPTIMAL), \
         patch.object(cp_model.CpSolver, "ObjectiveValue", return_value=999.0), \
         patch.object(cp_model.CpSolver, "BestObjectiveBound", return_value=999.0), \
         patch.object(cp_model.CpSolver, "BooleanValue") as mock_bool:
        
        mock_bool.side_effect = lambda var: any(
            var.Name() == f"x_{t}_{o}" for t, o in [("T0", "R1"), ("T1", "R2"), ("T2", "DROP")]
        )

        with pytest.raises(SolutionValidationError, match="CP-SAT solver objective integrity mismatch"):
            solve_cp_sat(prob)


# 11. Exact integer scaling vs explicit failure on unrepresentable costs
def test_exact_integer_scaling_and_unrepresentable_costs():
    # 1. Exact scaling with decimal costs
    prob_float = parse_problem_dict({
        "problem_id": "test_float_costs",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "cost_matrix": {
            "T0": {"R1": 1.25, "DROP": 5.5},
            "T1": {"R1": 2.75, "DROP": 4.25},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob_float)
    assert res.solver_status == "OPTIMAL"
    assert res.metadata["integer_scaling_factor"] == 100
    assert res.metadata["validated_objective"] == 5.5

    # 2. Unrepresentable non-terminating fraction fails explicitly rather than rounding silently
    prob_unrepresentable = parse_problem_dict({
        "problem_id": "test_unrepresentable",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "cost_matrix": {
            "T0": {"R1": 1.0 / 3.0, "DROP": 5.0},
        },
        "drop_enabled": True,
    })
    with pytest.raises(SolverExecutionError, match="exceeding maximum exact scaling limit"):
        solve_cp_sat(prob_unrepresentable)


# 12. Solver integration and defaults preservation
def test_solver_integration_and_defaults_preservation():
    prob = make_sample_problem("test_integration")

    # Registration check: default registry includes CP-SAT and, since P6/S2
    # (7f3274d), both Adaptive LNS adapters.
    reg_default = create_default_registry()
    assert reg_default.has(CP_SAT_SOLVER_ID)
    assert set(reg_default.list_solver_ids()) == {
        EXACT_REFERENCE_SOLVER_ID,
        CLASSICAL_HEURISTIC_SOLVER_ID,
        "quantum_local",
        CP_SAT_SOLVER_ID,
        ADAPTIVE_LNS_SOLVER_ID,
        ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    }

    reg_optout = create_default_registry(include_cp_sat=False)
    assert not reg_optout.has(CP_SAT_SOLVER_ID)

    reg_no_lns = create_default_registry(include_adaptive_lns=False)
    assert not reg_no_lns.has(ADAPTIVE_LNS_SOLVER_ID)
    assert not reg_no_lns.has(ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    assert reg_no_lns.has(CP_SAT_SOLVER_ID)

    # Manual registration check
    reg_manual = SolverRegistry()
    register_cp_sat_solver(reg_manual)
    assert reg_manual.has(CP_SAT_SOLVER_ID)

    # Auto solver mode selects CP-SAT by default for constrained resource allocation
    res_auto = solve(prob, solver_id=AUTO_SOLVER_ID)
    assert res_auto.solver_id == CP_SAT_SOLVER_ID

    # Legacy selection without prefer_cp_sat
    res_legacy = solve(prob, solver_id=AUTO_SOLVER_ID, prefer_cp_sat=False)
    assert res_legacy.solver_id == EXACT_REFERENCE_SOLVER_ID

    # Explicit CP-SAT request executes CP-SAT adapter
    res_cpsat = solve(prob, solver_id=CP_SAT_SOLVER_ID)
    assert res_cpsat.solver_id == CP_SAT_SOLVER_ID
    assert res_cpsat.solver_status == "OPTIMAL"
    assert res_cpsat.validation_status == "VALID"


# 13. Issue #157: _cp_sat_lite primitive & edge-case parity with official ortools.sat.python.cp_model
def test_cp_sat_lite_primitives_and_edge_cases_parity_with_official_cp_model():
    """Verify _cp_sat_lite primitives, edge cases, and real Validate() against official cp_model in an isolated subprocess."""
    import json
    import os
    import subprocess
    import sys

    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = """
import json
import pytest
from ortools.sat.python import cp_model as official_cp
from qit_solver import _cp_sat_lite as lite_cp

def build_and_check_primitives(mod):
    m = mod.CpModel()
    assert m.Validate() == ""
    assert m.validate() == ""
    assert not m.HasObjective()

    # Domains, FlatIntExpr offsets, negative & large (10**12) coefficients
    x = m.NewIntVar(-5, 10, "x")
    y = m.NewIntVarFromDomain(mod.Domain.FromIntervals([[-3, -1], [2, 6]]), "y")
    b1 = m.NewBoolVar("b1")
    b2 = m.NewBoolVar("b2")

    # OnlyEnforceIf with BoolVar, Not(), single literal, list, and bool/int constants
    m.Add(x + 3 >= 5).OnlyEnforceIf(b1)
    m.Add(x - y <= 4).OnlyEnforceIf([b1, b2.Not()])
    m.Add(y >= 2).OnlyEnforceIf(True)
    m.Add(x <= -100).OnlyEnforceIf(False)
    m.Add(y <= 6).OnlyEnforceIf(1)
    m.Add(x >= 100).OnlyEnforceIf(0)

    # BoolOr / BoolAnd / AtMostOne / ExactlyOne with constants and negated literals
    m.AddBoolOr([b1, b2.Not(), False])
    m.AddBoolAnd([b1, True])
    m.AddAtMostOne([b1.Not(), b2, False])
    m.AddExactlyOne([b1, False])

    # AddMaxEquality: both list form and varargs form with offsets
    z_list = m.NewIntVar(-20, 50, "z_list")
    z_varargs = m.NewIntVar(-20, 50, "z_varargs")
    m.AddMaxEquality(z_list, [x + 2, 2 * y - 1, -3])
    m.AddMaxEquality(z_varargs, x + 2, 2 * y - 1, -3)

    # Intervals & NoOverlap (fixed + optional with True/False/BoolVar/Not)
    iv1 = m.NewIntervalVar(x, 3, x + 3, "iv1")
    iv2 = m.NewOptionalIntervalVar(y, 2, y + 2, b1, "iv2")
    iv3 = m.NewOptionalIntervalVar(0, 10, 10, b2, "iv3")
    iv4 = m.NewOptionalIntervalVar(0, 5, 5, False, "iv4")
    m.AddNoOverlap([iv1, iv2, iv3, iv4])

    # AddCircuit with self-loop and optional arcs
    arc01 = m.NewBoolVar("arc01")
    arc10 = m.NewBoolVar("arc10")
    self0 = m.NewBoolVar("self0")
    self1 = m.NewBoolVar("self1")
    m.AddCircuit([(0, 1, arc01), (1, 0, arc10), (0, 0, self0), (1, 1, self1)])
    m.Add(arc01 == 1)

    # Empty AddCircuit must raise ValueError
    try:
        m.AddCircuit([])
        raise AssertionError("AddCircuit([]) did not raise ValueError")
    except ValueError:
        pass

    # Large (10**12) and negative coefficients in Maximize objective
    BIG = 10**12
    m.Maximize(BIG * b1 - BIG * b2 + 5 * z_list + 3 * z_varargs - 2 * x + 7)
    assert m.HasObjective()
    assert m.Validate() == ""

    solver = mod.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    status = solver.Solve(m)
    return {
        "status": solver.StatusName(status),
        "obj": solver.ObjectiveValue(),
        "bound": solver.BestObjectiveBound(),
        "x": solver.Value(x),
        "y": solver.Value(y),
        "b1": solver.BooleanValue(b1),
        "b2": solver.BooleanValue(b2),
        "not_b2": solver.BooleanValue(b2.Not()),
        "z_list": solver.Value(z_list),
        "z_varargs": solver.Value(z_varargs),
        "arc01": solver.BooleanValue(arc01),
        "arc10": solver.BooleanValue(arc10),
        "self0": solver.BooleanValue(self0),
        "self1": solver.BooleanValue(self1),
    }

res_off = build_and_check_primitives(official_cp)
res_lite = build_and_check_primitives(lite_cp)
assert res_off == res_lite, (res_off, res_lite)

# Constant objectives: Minimize(0), Maximize(0), Minimize(42), Maximize(-17)
for direction in ("min", "max"):
    for const_val in (0, 42, -17, True, False):
        results = []
        for mod in (official_cp, lite_cp):
            m = mod.CpModel()
            v = m.NewIntVar(0, 5, "v")
            if direction == "min":
                m.Minimize(const_val)
            else:
                m.Maximize(const_val)
            assert m.Validate() == ""
            s = mod.CpSolver()
            st = s.Solve(m)
            results.append((s.StatusName(st), s.ObjectiveValue(), s.BestObjectiveBound()))
        assert results[0] == results[1], (direction, const_val, results)

# Real MODEL_INVALID detection via Validate() and Solve() (domain lb > ub)
for mod in (official_cp, lite_cp):
    m_inv = mod.CpModel()
    m_inv.NewIntVar(10, 5, "bad_var")
    val_msg = m_inv.Validate()
    assert val_msg != "", f"{mod.__name__} failed to detect invalid domain"
    s_inv = mod.CpSolver()
    st_inv = s_inv.Solve(m_inv)
    assert st_inv == mod.MODEL_INVALID
    assert s_inv.StatusName(st_inv) == "MODEL_INVALID"

# Real INFEASIBLE detection
for mod in (official_cp, lite_cp):
    m_inf = mod.CpModel()
    u = m_inf.NewIntVar(0, 5, "u")
    m_inf.Add(u >= 4)
    m_inf.Add(u <= 2)
    assert m_inf.Validate() == ""
    s_inf = mod.CpSolver()
    st_inf = s_inf.Solve(m_inf)
    assert st_inf == mod.INFEASIBLE
    assert s_inf.StatusName(st_inf) == "INFEASIBLE"

print(json.dumps({"parity": "OK", "primitive_result": res_lite}))
"""
    env = os.environ.copy()
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        cwd=worktree_root,
        env=env,
        timeout=30.0,
        check=False,
    )
    assert proc.returncode == 0, f"Primitive parity subprocess failed:\n{proc.stderr.decode(errors='replace')}"
    payload = json.loads(proc.stdout.decode("utf-8"))
    assert payload["parity"] == "OK"


# 14. Issue #157: Differential parity on random allocation and scheduling instances
def test_cp_sat_lite_differential_random_allocation_and_scheduling_parity():
    """Compare _cp_sat_lite against official ortools.sat.python.cp_model on random allocation and manufacturing scheduling."""
    import json
    import os
    import subprocess
    import sys

    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = """
import glob
import json
import math
import random
from unittest.mock import patch
from ortools.sat.python import cp_model as official_cp
from qit_solver import _cp_sat_lite as lite_cp
import qit_solver.cp_sat as qit_cpsat
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (
    solve_scheduling_cp_sat,
    validate_scheduling_candidate,
)

rng = random.Random(20260411)
alloc_checked = 0

for idx in range(25):
    num_tasks = rng.randint(2, 6)
    num_res = rng.randint(2, 4)
    tasks = [f"T{i}" for i in range(num_tasks)]
    resources = [f"R{j}" for j in range(num_res)]
    drop_enabled = (idx % 3 != 0)
    force_infeasible = (not drop_enabled and idx % 2 == 0)
    if force_infeasible:
        capacities = {r: (1 if j == 0 else num_tasks) for j, r in enumerate(resources)}
    elif not drop_enabled:
        capacities = {r: rng.randint(2, num_tasks) for r in resources}
    else:
        capacities = {r: rng.randint(1, max(1, num_tasks - 1)) for r in resources}

    cost_matrix = {}
    task_eligibility = {}
    for t in tasks:
        if force_infeasible:
            elig = [resources[0]]
        else:
            elig = rng.sample(resources, k=rng.randint(1, len(resources)))
        row = {r: round(rng.uniform(0.5, 25.0), 2) for r in resources}
        if drop_enabled:
            elig = list(elig) + ["DROP"]
            row["DROP"] = round(rng.uniform(15.0, 50.0), 2)
        cost_matrix[t] = row
        task_eligibility[t] = elig

    prob = parse_problem_dict({
        "problem_id": f"diff_alloc_{idx}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "task_eligibility": task_eligibility,
        "drop_enabled": drop_enabled,
        "drop_option": "DROP",
    })

    for seed in (1, 42):
        cfg = {"seed": seed, "num_workers": 1, "time_limit": 2.0, "raise_on_infeasible": False}
        with patch.object(qit_cpsat, "cp_model", official_cp), patch.object(qit_cpsat, "_get_cp_model", return_value=official_cp):
            m_off, _, scale_off, *_ = qit_cpsat.build_cp_sat_model(prob)
            assert m_off.Validate() == ""
            res_off = qit_cpsat.solve_cp_sat(prob, config=cfg)
        with patch.object(qit_cpsat, "cp_model", lite_cp), patch.object(qit_cpsat, "_get_cp_model", return_value=lite_cp):
            m_lite, _, scale_lite, *_ = qit_cpsat.build_cp_sat_model(prob)
            assert m_lite.Validate() == ""
            res_lite = qit_cpsat.solve_cp_sat(prob, config=cfg)

        assert scale_off == scale_lite
        assert res_off.solver_status == res_lite.solver_status, (idx, seed, res_off.solver_status, res_lite.solver_status)
        assert res_off.metadata["proven_optimality_status"] == res_lite.metadata["proven_optimality_status"]
        if res_off.solver_status in ("OPTIMAL", "FEASIBLE"):
            assert math.isclose(res_off.solver_reported_objective, res_lite.solver_reported_objective, abs_tol=1e-9)
            assert math.isclose(res_off.metadata["best_objective_bound"], res_lite.metadata["best_objective_bound"], abs_tol=1e-9)
            assert res_off.assignment == res_lite.assignment
        alloc_checked += 1

sched_checked = 0
for path in sorted(glob.glob("fixtures/manufacturing_scenarios/mfg_scenario_*.json")):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    try:
        prob_mfg = parse_problem_dict(raw)
    except Exception:
        continue
    objectives = ["makespan"]
    if prob_mfg.due_dates is not None and not (set(prob_mfg.jobs) - set(prob_mfg.due_dates)):
        objectives.extend(["min_total_tardiness", "min_weighted_tardiness"])
    for mode in objectives:
        cfg_mfg = {"objective": mode, "time_limit": 2.0, "num_workers": 1, "random_seed": 42}
        err_off = None
        err_lite = None
        r_off = None
        r_lite = None
        with patch.object(qit_cpsat, "cp_model", official_cp), patch.object(qit_cpsat, "_get_cp_model", return_value=official_cp):
            try:
                r_off = solve_scheduling_cp_sat(prob_mfg, config=cfg_mfg)
            except Exception as exc:
                err_off = (type(exc).__name__, str(exc))
        with patch.object(qit_cpsat, "cp_model", lite_cp), patch.object(qit_cpsat, "_get_cp_model", return_value=lite_cp):
            try:
                r_lite = solve_scheduling_cp_sat(prob_mfg, config=cfg_mfg)
            except Exception as exc:
                err_lite = (type(exc).__name__, str(exc))

        assert err_off == err_lite, (path, mode, err_off, err_lite)
        if err_off is None:
            assert r_off.solver_status == r_lite.solver_status, (path, mode, r_off.solver_status, r_lite.solver_status)
            v_off = validate_scheduling_candidate(prob_mfg, r_off, objective=mode)
            v_lite = validate_scheduling_candidate(prob_mfg, r_lite, objective=mode)
            assert v_off.validation_status == v_lite.validation_status == "VALID"
            assert math.isclose(r_off.reported_objective, r_lite.reported_objective, abs_tol=1e-9)
            assert math.isclose(r_off.metadata["best_objective_bound"], r_lite.metadata["best_objective_bound"], abs_tol=1e-9)
            assert [(a.job_id, a.machine_id, a.start_time, a.completion_time) for a in r_off.scheduled_jobs] == [
                (a.job_id, a.machine_id, a.start_time, a.completion_time) for a in r_lite.scheduled_jobs
            ]
        sched_checked += 1

print(json.dumps({"alloc_checked": alloc_checked, "sched_checked": sched_checked}))
"""
    env = os.environ.copy()
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        cwd=worktree_root,
        env=env,
        timeout=60.0,
        check=False,
    )
    assert proc.returncode == 0, f"Differential parity subprocess failed:\n{proc.stderr.decode(errors='replace')}"
    summary = json.loads(proc.stdout.decode("utf-8"))
    assert summary["alloc_checked"] == 50
    assert summary["sched_checked"] >= 5
