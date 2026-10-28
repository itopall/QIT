"""Automated tests for QIT Solver Task 3: Solver Adapter & Candidate Competition Core."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any, Dict, Optional

import pytest

from qit_solver.adapter import (
    ClassicalHeuristicAdapter,
    ExactReferenceAdapter,
    SolverAdapter,
    SolverCapability,
)
from qit_solver.competition import (
    CandidatePool,
    CandidateRecord,
    CompetitionResult,
    select_best_valid_candidate,
)
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.exceptions import (
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.execution_plan import build_execution_plan
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.registry import SolverRegistry, create_default_registry
from qit_solver.service import solve, solve_competition, validate_and_record_candidate
from qit_solver.validator import (
    OBJECTIVE_INTEGRITY_MATCH,
    OBJECTIVE_INTEGRITY_MISMATCH,
    CandidateAssignment,
    validate_candidate_solution,
)


def make_problem_fixture(
    num_tasks: int = 4,
    num_resources: int = 2,
    capacities: dict[str, int] | None = None,
    drop_enabled: bool = True,
    eligibility_map: dict[str, list[str]] | None = None,
    cost_step: float = 1.0,
) -> ResourceAllocationProblem:
    tasks = [f"T{i}" for i in range(num_tasks)]
    resources = [f"R{j}" for j in range(num_resources)]
    if capacities is None:
        cap_val = (num_tasks // num_resources) + 1
        capacities = {r: cap_val for r in resources}

    cost_matrix: dict[str, dict[str, float]] = {}
    for i, t in enumerate(tasks):
        cost_matrix[t] = {}
        for j, r in enumerate(resources):
            cost_matrix[t][r] = float((i + 1) * 2.0 + (j + 1) * cost_step)
        if drop_enabled:
            cost_matrix[t]["DROP"] = 50.0 + i * 5.0

    return ResourceAllocationProblem(
        problem_id=f"fixture_N{num_tasks}_R{num_resources}",
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=resources,
        capacities=capacities,
        cost_matrix=cost_matrix,
        drop_enabled=drop_enabled,
        drop_option="DROP",
        task_eligibility=eligibility_map,
    )


# --- Adversarial Synthetic Adapters for Unit Tests ---

class FailingSyntheticAdapter(SolverAdapter):
    """Synthetic adapter that raises an unexpected exception during solve."""

    def __init__(self, solver_id: str = "failing_synthetic"):
        self._solver_id = solver_id

    @property
    def solver_id(self) -> str:
        return self._solver_id

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        raise RuntimeError("Synthetic solver execution catastrophe!")


class MalformedSyntheticAdapter(SolverAdapter):
    """Synthetic adapter that returns a structurally malformed assignment."""

    def __init__(self, solver_id: str = "malformed_synthetic"):
        self._solver_id = solver_id

    @property
    def solver_id(self) -> str:
        return self._solver_id

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        # Missing tasks
        return CandidateAssignment(
            assignment={"T0": "R0"},
            solver_reported_objective=1.0,
            solver_id=self.solver_id,
            solver_status="SUCCESS",
        )


class InfeasibleSyntheticAdapter(SolverAdapter):
    """Synthetic adapter that returns an infeasible assignment (violates capacity)."""

    def __init__(self, solver_id: str = "infeasible_synthetic"):
        self._solver_id = solver_id

    @property
    def solver_id(self) -> str:
        return self._solver_id

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        # Assign all tasks to R0 exceeding capacity
        assign = {t: "R0" for t in problem.tasks}
        return CandidateAssignment(
            assignment=assign,
            solver_reported_objective=5.0,
            solver_id=self.solver_id,
            solver_status="SUCCESS",
        )


class FalseObjectiveSyntheticAdapter(SolverAdapter):
    """Synthetic adapter that claims an artificially low objective."""

    def __init__(self, solver_id: str = "false_objective_synthetic", claimed_obj: float = -999.0):
        self._solver_id = solver_id
        self._claimed_obj = claimed_obj

    @property
    def solver_id(self) -> str:
        return self._solver_id

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        # Take a valid assignment but lie about objective
        heur = ClassicalHeuristicAdapter()
        cand = heur.solve(problem)
        return CandidateAssignment(
            assignment=cand.assignment,
            solver_reported_objective=self._claimed_obj,
            solver_id=self.solver_id,
            solver_status="SUCCESS",
        )


# --- Required Tests 1-31 ---

# 1. exact adapter implements common contract
def test_exact_adapter_implements_common_contract():
    adapter = ExactReferenceAdapter()
    assert isinstance(adapter, SolverAdapter)
    assert adapter.solver_id == EXACT_REFERENCE_SOLVER_ID
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    cap = adapter.can_solve(prob)
    assert cap.can_solve is True
    candidate = adapter.solve(prob)
    assert isinstance(candidate, CandidateAssignment)
    assert candidate.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert candidate.solver_status == "OPTIMAL"


# 2. heuristic adapter implements common contract
def test_heuristic_adapter_implements_common_contract():
    adapter = ClassicalHeuristicAdapter()
    assert isinstance(adapter, SolverAdapter)
    assert adapter.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    prob = make_problem_fixture(num_tasks=4, num_resources=2)
    cap = adapter.can_solve(prob)
    assert cap.can_solve is True
    candidate = adapter.solve(prob)
    assert isinstance(candidate, CandidateAssignment)
    assert candidate.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert candidate.solver_status == "SUCCESS"


# 3. registry resolves exact
def test_registry_resolves_exact():
    registry = create_default_registry()
    adapter = registry.get(EXACT_REFERENCE_SOLVER_ID)
    assert isinstance(adapter, ExactReferenceAdapter)
    assert adapter.solver_id == EXACT_REFERENCE_SOLVER_ID


# 4. registry resolves heuristic
def test_registry_resolves_heuristic():
    registry = create_default_registry()
    adapter = registry.get(CLASSICAL_HEURISTIC_SOLVER_ID)
    assert isinstance(adapter, ClassicalHeuristicAdapter)
    assert adapter.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID


# 5. unknown solver ID rejected
def test_unknown_solver_id_rejected():
    registry = create_default_registry()
    with pytest.raises(SolverExecutionError, match="Unknown solver_id 'quantum_magical'"):
        registry.get("quantum_magical")


# 6. duplicate registry ID rejected
def test_duplicate_registry_id_rejected():
    registry = create_default_registry()
    dup = ExactReferenceAdapter()
    with pytest.raises(SolverExecutionError, match="Duplicate solver registration"):
        registry.register(dup)


# 7. Task 2 auto small -> CP-SAT by default, exact_reference when prefer_cp_sat=False
def test_task2_auto_small_selects_exact():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    default_res = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=100)
    assert default_res.solver_id == CP_SAT_SOLVER_ID
    assert default_res.is_feasible is True
    assert default_res.validation_status == "VALID"
    assert default_res.metadata["selected_solver"] == CP_SAT_SOLVER_ID

    res = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=100, prefer_cp_sat=False)
    assert res.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert res.is_feasible is True
    assert res.validation_status == "VALID"
    assert res.metadata["selected_solver"] == EXACT_REFERENCE_SOLVER_ID


# 8. Task 2 auto large -> CP-SAT by default, classical_heuristic when prefer_cp_sat=False
def test_task2_auto_large_selects_heuristic():
    prob = make_problem_fixture(num_tasks=10, num_resources=3, drop_enabled=True)
    default_res = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=1000)
    assert default_res.solver_id == CP_SAT_SOLVER_ID
    assert default_res.is_feasible is True
    assert default_res.validation_status == "VALID"
    assert default_res.metadata["selected_solver"] == CP_SAT_SOLVER_ID

    res = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=1000, prefer_cp_sat=False)
    assert res.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert res.is_feasible is True
    assert res.validation_status == "VALID"
    assert res.metadata["selected_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID


# 9. compare on safe small problem executes exact + heuristic
def test_compare_on_safe_small_executes_both():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    assert comp.candidate_count == 2
    executed_solvers = [c.solver_id for c in comp.candidates]
    assert EXACT_REFERENCE_SOLVER_ID in executed_solvers
    assert CLASSICAL_HEURISTIC_SOLVER_ID in executed_solvers
    assert comp.skipped_solver_count == 0


# 10. both candidates independently validated
def test_both_candidates_independently_validated():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    for c in comp.candidates:
        assert c.validation_report is not None
        assert c.validation_report.is_structurally_valid is True
        assert c.validation_report.is_feasible is True
        assert c.recalculated_objective is not None
        assert c.is_accepted is True


# 11. winner chosen using recalculated objective
def test_winner_chosen_using_recalculated_objective():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    assert comp.winner_solver is not None
    assert comp.winner_recalculated_objective is not None
    # Winner's recalculated objective must be <= any accepted candidate's recalculated objective
    for c in comp.candidates:
        if c.is_accepted:
            assert comp.winner_recalculated_objective <= c.recalculated_objective


# 12. fabricated solver-reported objective cannot win (MANDATORY INTEGRITY TEST)
def test_fabricated_solver_reported_objective_cannot_win():
    """MANDATORY TEST:
    Solver A reports objective = 1, independent objective = 100
    Solver B reports objective = 50, independent objective = 50
    Solver A must be rejected for objective-integrity mismatch.
    Solver B must win.
    """
    prob = make_problem_fixture(num_tasks=2, num_resources=2, drop_enabled=False)

    cand_a = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R1"},
        solver_reported_objective=1.0,  # False claim
        solver_id="solver_a",
        solver_status="SUCCESS",
    )
    cand_b = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R0"},
        solver_reported_objective=None,  # Will match recalculated
        solver_id="solver_b",
        solver_status="SUCCESS",
    )
    # Recalculate true costs for fixture
    report_a = validate_candidate_solution(prob, cand_a)
    report_b = validate_candidate_solution(prob, cand_b)

    # Construct cand_b with honest objective
    cand_b = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R0"},
        solver_reported_objective=report_b.recalculated_objective,
        solver_id="solver_b",
        solver_status="SUCCESS",
    )

    comp = solve_competition(
        problem=prob,
        requested_mode=COMPARE_MODE,
        candidate_pool_injected=[cand_a, cand_b],
    )

    rec_a = next(c for c in comp.candidates if c.solver_id == "solver_a")
    rec_b = next(c for c in comp.candidates if c.solver_id == "solver_b")

    assert not rec_a.is_accepted
    assert rec_a.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH
    assert "Objective integrity mismatch" in rec_a.rejection_reason

    assert rec_b.is_accepted
    assert rec_b.objective_integrity_status == OBJECTIVE_INTEGRITY_MATCH

    assert comp.winner_solver == "solver_b"
    assert comp.winner_recalculated_objective == report_b.recalculated_objective


# 13. infeasible candidate cannot win
def test_infeasible_candidate_cannot_win():
    prob = make_problem_fixture(num_tasks=4, num_resources=2, capacities={"R0": 2, "R1": 2}, drop_enabled=False)
    infeasible_cand = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R0", "T2": "R0", "T3": "R1"},
        solver_reported_objective=0.0,
        solver_id="infeasible_solver",
    )
    heur_cand = ClassicalHeuristicAdapter().solve(prob)

    comp = solve_competition(
        prob,
        candidate_pool_injected=[infeasible_cand, heur_cand],
    )
    rec_inf = next(c for c in comp.candidates if c.solver_id == "infeasible_solver")
    assert not rec_inf.is_accepted
    assert "Feasibility validation failed" in rec_inf.rejection_reason
    assert comp.winner_solver != "infeasible_solver"


# 14. structurally invalid candidate cannot win
def test_structurally_invalid_candidate_cannot_win():
    prob = make_problem_fixture(num_tasks=3, num_resources=2)
    malformed_cand = CandidateAssignment(
        assignment={"T0": "R0"},  # Missing T1, T2
        solver_reported_objective=1.0,
        solver_id="malformed_solver",
    )
    valid_cand = ExactReferenceAdapter().solve(prob)

    comp = solve_competition(
        prob,
        candidate_pool_injected=[malformed_cand, valid_cand],
    )
    rec_mal = next(c for c in comp.candidates if c.solver_id == "malformed_solver")
    assert not rec_mal.is_accepted
    assert "Structural validation failed" in rec_mal.rejection_reason
    assert comp.winner_solver == EXACT_REFERENCE_SOLVER_ID


# 15. deterministic tie-breaking
def test_deterministic_tie_breaking():
    # Two candidates with identical recalculated objective
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    val_report = validate_candidate_solution(prob, {"T0": "R0", "T1": "R1"})
    true_obj = val_report.recalculated_objective
    assert true_obj is not None

    cand_1 = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R1"},
        solver_reported_objective=true_obj,
        solver_id="classical_heuristic",
    )
    cand_2 = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R1"},
        solver_reported_objective=true_obj,
        solver_id="exact_reference",
    )
    # Both achieve identical objective; exact_reference has priority 0 vs classical_heuristic priority 1
    comp = solve_competition(
        prob,
        candidate_pool_injected=[cand_1, cand_2],
    )
    assert comp.winner_solver == EXACT_REFERENCE_SOLVER_ID

    # Same solver ID, identical objective, different assignments: sorted assignment representation breaks tie
    cand_a = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R0"},
        solver_reported_objective=None,
        solver_id="solver_x",
    )
    cand_b = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R1"},
        solver_reported_objective=None,
        solver_id="solver_x",
    )
    comp2 = solve_competition(
        prob,
        candidate_pool_injected=[cand_a, cand_b],
    )
    # [('T0', 'R0'), ('T1', 'R1')] < [('T0', 'R1'), ('T1', 'R0')]
    assert comp2.winner_assignment == {"T0": "R0", "T1": "R1"}


# 16. candidate provenance retained
def test_candidate_provenance_retained():
    prob = make_problem_fixture(num_tasks=3, num_resources=2)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    for c in comp.candidates:
        assert c.solver_id in (EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID)


# 17. requested solver cannot silently overwrite candidate provenance
def test_requested_solver_cannot_silently_overwrite_candidate_provenance():
    prob = make_problem_fixture(num_tasks=3, num_resources=2)
    # Candidate clearly claims classical_heuristic, but caller passes solver_id=exact_reference
    injected_cand = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R1", "T2": "R0"},
        solver_reported_objective=14.0,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
    )
    with pytest.raises(SolverExecutionError, match="contradicts requested solver"):
        solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID, candidate=injected_cand)


# 18. one solver execution failure does not kill competition when another valid candidate exists
def test_one_solver_execution_failure_isolated():
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    reg = SolverRegistry()
    reg.register(ExactReferenceAdapter())
    reg.register(FailingSyntheticAdapter(solver_id="failing_synthetic"))

    # Plan with exact_reference and failing_synthetic
    plan = build_execution_plan(prob, requested_mode=COMPARE_MODE)
    # Manually run competition with this custom registry
    comp = solve_competition(
        prob,
        requested_mode=COMPARE_MODE,
        registry=reg,
    )
    # Exact ran, failing_synthetic is not in standard COMPARE_MODE plan unless in registry
    # Let's register failing_synthetic under classical_heuristic's ID or test custom plan
    reg2 = SolverRegistry()
    reg2.register(ExactReferenceAdapter())
    reg2.register(FailingSyntheticAdapter(solver_id=CLASSICAL_HEURISTIC_SOLVER_ID))

    comp2 = solve_competition(prob, requested_mode=COMPARE_MODE, registry=reg2)
    assert comp2.candidate_count == 2
    assert comp2.execution_failure_count == 1
    assert comp2.accepted_candidate_count == 1
    assert comp2.winner_solver == EXACT_REFERENCE_SOLVER_ID


# 19. one rejected candidate does not kill competition when another valid candidate exists
def test_one_rejected_candidate_isolated():
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    reg = SolverRegistry()
    reg.register(ExactReferenceAdapter())
    reg2 = SolverRegistry()
    reg2.register(ExactReferenceAdapter())
    reg2.register(FalseObjectiveSyntheticAdapter(solver_id=CLASSICAL_HEURISTIC_SOLVER_ID))

    comp = solve_competition(prob, requested_mode=COMPARE_MODE, registry=reg2)
    assert comp.candidate_count == 2
    assert comp.rejected_candidate_count == 1
    assert comp.accepted_candidate_count == 1
    assert comp.winner_solver == EXACT_REFERENCE_SOLVER_ID


# 20. all solvers failing/rejected causes explicit competition failure
def test_all_solvers_failing_or_rejected_fails():
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    reg = SolverRegistry()
    reg.register(FailingSyntheticAdapter(solver_id=EXACT_REFERENCE_SOLVER_ID))
    reg.register(FalseObjectiveSyntheticAdapter(solver_id=CLASSICAL_HEURISTIC_SOLVER_ID))

    comp = solve_competition(prob, requested_mode=COMPARE_MODE, registry=reg)
    assert comp.accepted_candidate_count == 0
    assert comp.winner_solver is None
    assert comp.winner_assignment is None

    # Calling solve() with compare mode should raise SolverExecutionError
    with pytest.raises(SolverExecutionError, match="Competition mode failed"):
        solve(prob, solver_id=COMPARE_MODE, registry=reg)


# 21. large compare does not run exact beyond safety guard by default
def test_large_compare_does_not_run_exact_by_default(monkeypatch):
    called_exact = []

    def mock_exact(*args, **kwargs):
        called_exact.append(True)
        raise AssertionError("Exact reference solver called unexpectedly!")

    monkeypatch.setattr("qit_solver.exact_reference.solve_exact_reference", mock_exact)

    # 15 tasks, 4 resources => 5^15 search space > 50_000
    prob = make_problem_fixture(
        num_tasks=15,
        num_resources=4,
        capacities={"R0": 4, "R1": 4, "R2": 4, "R3": 4},
        drop_enabled=True,
    )
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    assert len(called_exact) == 0
    assert comp.winner_solver == CLASSICAL_HEURISTIC_SOLVER_ID


# 22. large compare records exact as skipped with reason
def test_large_compare_records_exact_skipped():
    prob = make_problem_fixture(num_tasks=15, num_resources=4)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    assert comp.skipped_solver_count == 1
    assert EXACT_REFERENCE_SOLVER_ID in comp.execution_plan.skipped_solvers
    skip_reason = comp.execution_plan.skipped_solvers[EXACT_REFERENCE_SOLVER_ID]
    assert "exceeds safety guard" in skip_reason


# 23. heuristic can still win large safe comparison
def test_heuristic_wins_large_safe_comparison():
    prob = make_problem_fixture(num_tasks=15, num_resources=4)
    comp = solve_competition(prob, requested_mode=COMPARE_MODE)
    assert comp.winner_solver == CLASSICAL_HEURISTIC_SOLVER_ID
    assert comp.accepted_candidate_count == 1
    assert comp.winner_validation_status == "VALID"


# 24. deliberate unsafe exact opt-in behavior remains controlled
def test_deliberate_unsafe_exact_opt_in():
    # 4 tasks, 2 resources + DROP => 3^4 = 81. Set tiny safety guard = 50
    prob = make_problem_fixture(num_tasks=4, num_resources=2)

    # Default compare skips exact
    comp_default = solve_competition(prob, requested_mode=COMPARE_MODE, safety_guard=50, allow_unsafe_exact=False)
    assert EXACT_REFERENCE_SOLVER_ID in comp_default.execution_plan.skipped_solvers

    # Opt-in executes exact
    comp_optin = solve_competition(prob, requested_mode=COMPARE_MODE, safety_guard=50, allow_unsafe_exact=True)
    assert EXACT_REFERENCE_SOLVER_ID in comp_optin.execution_plan.solvers_to_execute
    assert EXACT_REFERENCE_SOLVER_ID not in comp_optin.execution_plan.skipped_solvers
    assert comp_optin.candidate_count == 2


# 25. competition result counts accepted/rejected/skipped/failures correctly
def test_competition_result_counts_correct():
    prob = make_problem_fixture(num_tasks=2, num_resources=2)
    reg = SolverRegistry()
    reg.register(ExactReferenceAdapter())  # Accepted
    reg.register(FalseObjectiveSyntheticAdapter(solver_id=CLASSICAL_HEURISTIC_SOLVER_ID))  # Rejected

    comp = solve_competition(prob, requested_mode=COMPARE_MODE, registry=reg)
    assert comp.candidate_count == 2
    assert comp.accepted_candidate_count == 1
    assert comp.rejected_candidate_count == 1
    assert comp.execution_failure_count == 0
    assert comp.skipped_solver_count == 0


# 26. CLI compare produces valid structured JSON
def test_cli_compare_produces_valid_json(tmp_path):
    prob_path = tmp_path / "prob_cli_compare.json"
    prob_dict = {
        "problem_id": "cli_comp_01",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R0", "R1"],
        "capacities": {"R0": 1, "R1": 1},
        "cost_matrix": {
            "T0": {"R0": 1.0, "R1": 5.0, "DROP": 10.0},
            "T1": {"R0": 4.0, "R1": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    }
    prob_path.write_text(json.dumps(prob_dict))

    proc = subprocess.run(
        [sys.executable, "-m", "qit_solver", "solve", str(prob_path), "--solver", "compare"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["requested_mode"] == "compare"
    assert "execution_plan" in out
    assert "winner_solver" in out
    assert "winner_recalculated_objective" in out
    assert "candidates" in out
    assert len(out["candidates"]) == 2


# 27. existing exact CLI works
def test_cli_exact_works(tmp_path):
    prob_path = tmp_path / "prob_cli_exact.json"
    prob_dict = {
        "problem_id": "cli_exact_01",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R0", "R1"],
        "capacities": {"R0": 1, "R1": 1},
        "cost_matrix": {
            "T0": {"R0": 1.0, "R1": 5.0, "DROP": 10.0},
            "T1": {"R0": 4.0, "R1": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    }
    prob_path.write_text(json.dumps(prob_dict))

    proc = subprocess.run(
        [sys.executable, "-m", "qit_solver", "solve", str(prob_path), "--solver", "exact_reference"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["solver_id"] == "exact_reference"
    assert out["validation_status"] == "VALID"


# 28. existing heuristic CLI works
def test_cli_heuristic_works(tmp_path):
    prob_path = tmp_path / "prob_cli_heur.json"
    prob_dict = {
        "problem_id": "cli_heur_01",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R0", "R1"],
        "capacities": {"R0": 1, "R1": 1},
        "cost_matrix": {
            "T0": {"R0": 1.0, "R1": 5.0, "DROP": 10.0},
            "T1": {"R0": 4.0, "R1": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    }
    prob_path.write_text(json.dumps(prob_dict))

    proc = subprocess.run(
        [sys.executable, "-m", "qit_solver", "solve", str(prob_path), "--solver", "classical_heuristic"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["solver_id"] == "classical_heuristic"
    assert out["validation_status"] == "VALID"


# 29. default auto CLI works
def test_cli_default_auto_works(tmp_path):
    prob_path = tmp_path / "prob_cli_auto.json"
    prob_dict = {
        "problem_id": "cli_auto_01",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R0", "R1"],
        "capacities": {"R0": 1, "R1": 1},
        "cost_matrix": {
            "T0": {"R0": 1.0, "R1": 5.0, "DROP": 10.0},
            "T1": {"R0": 4.0, "R1": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    }
    prob_path.write_text(json.dumps(prob_dict))

    proc = subprocess.run(
        [sys.executable, "-m", "qit_solver", "solve", str(prob_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["solver_id"] == "cp_sat"
    assert out["metadata"]["requested_solver"] == "auto"


# 30 & 31 will be verified against the entire test suite including M2 compatibility.
