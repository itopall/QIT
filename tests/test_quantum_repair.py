"""Tests for provenance-aware classical repair module and quantum search integration."""

import pytest
from types import SimpleNamespace

from qit_solver.adapter import QuantumLocalAdapter
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import encode_problem
from qit_solver.quantum_quality import quality_fixtures
from qit_solver.quantum_repair import (
    PROVENANCE_CLASSICAL_REPAIRED,
    PROVENANCE_RAW_QUANTUM_FEASIBLE,
    PROVENANCE_REPAIR_FAILED,
    assignment_to_bitstring,
    bitstring_hamming_distance,
    repair_assignment,
    repair_quantum_sample,
)
from qit_solver.quantum_search import quantum_candidate
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


def _make_problem(
    tasks=("A", "B"),
    resources=("R1", "R2"),
    capacities=None,
    costs=None,
    drop=False,
    penalties=None,
    eligibility=None,
    problem_id="test_repair_problem",
):
    caps = capacities or {r: 1 for r in resources}
    cost_mat = costs or {
        "A": {"R1": 1.0, "R2": 5.0},
        "B": {"R1": 5.0, "R2": 2.0},
    }
    return ResourceAllocationProblem(
        problem_id=problem_id,
        problem_type="constrained_resource_allocation",
        tasks=list(tasks),
        resources=list(resources),
        capacities=caps,
        cost_matrix=cost_mat,
        drop_enabled=drop,
        drop_penalties=penalties,
        task_eligibility=eligibility,
    )


def test_all_zero_bitstring_repair():
    """All-zero bitstring (missing task assignments) is repaired to a valid, feasible state."""
    problem = _make_problem()
    encoding = encode_problem(problem)
    all_zeros = "0" * encoding.num_logical_variables

    result = repair_quantum_sample(all_zeros, problem, encoding)

    assert result.status == PROVENANCE_CLASSICAL_REPAIRED
    assert result.repaired_assignment is not None
    assert set(result.repaired_assignment.keys()) == set(problem.tasks)
    assert result.repair_distance == 2  # exactly two 1s needed for two tasks
    assert result.recalculated_objective == 3.0  # A -> R1 (cost 1.0) + B -> R2 (cost 2.0)
    assert result.repaired_bitstring is not None
    assert bitstring_hamming_distance(all_zeros, result.repaired_bitstring) == result.repair_distance

    # Independent validation
    cand = CandidateAssignment(assignment=result.repaired_assignment, solver_reported_objective=result.recalculated_objective)
    report = validate_candidate_solution(problem, cand)
    assert report.is_structurally_valid is True
    assert report.is_feasible is True
    assert report.total_capacity_violations == 0
    assert report.recalculated_objective == 3.0


def test_multiple_active_options_repair():
    """Tasks with multiple active bits are deterministically resolved to the lowest-cost option."""
    # A has options R1 (cost 1.0) and R2 (cost 5.0).
    # B has options R1 (cost 5.0) and R2 (cost 2.0).
    problem = _make_problem()
    encoding = encode_problem(problem)

    # Qubit mapping:
    # Qubit 0: (A, R1), Qubit 1: (A, R2), Qubit 2: (B, R1), Qubit 3: (B, R2)
    # Bitstring: all qubits active ("1111")
    all_ones = "1" * encoding.num_logical_variables

    result = repair_quantum_sample(all_ones, problem, encoding)

    assert result.status == PROVENANCE_CLASSICAL_REPAIRED
    # A should select R1 (cost 1.0 < 5.0), B should select R2 (cost 2.0 < 5.0)
    assert result.repaired_assignment == {"A": "R1", "B": "R2"}
    assert result.recalculated_objective == 3.0

    cand = CandidateAssignment(assignment=result.repaired_assignment, solver_reported_objective=result.recalculated_objective)
    report = validate_candidate_solution(problem, cand)
    assert report.is_feasible is True
    assert report.total_capacity_violations == 0


def test_capacity_overload_repair():
    """Capacity conflicts are resolved by shifting tasks to respect resource limits."""
    # R1 has capacity 1, R2 has capacity 1. Both tasks assigned to R1.
    problem = _make_problem()
    encoding = encode_problem(problem)

    # Qubit 0: (A, R1)=1, Qubit 1: (A, R2)=0, Qubit 2: (B, R1)=1, Qubit 3: (B, R2)=0
    # Qiskit reversed bitstring order: q3 q2 q1 q0 -> '0101'
    both_r1_bitstring = "0101"

    # Verify that raw bitstring is structurally valid but infeasible due to capacity
    raw_decoded = decode_quantum_sample(both_r1_bitstring, problem, encoding)
    assert raw_decoded == {"A": "R1", "B": "R1"}
    raw_report = validate_candidate_solution(problem, CandidateAssignment(assignment=raw_decoded))
    assert raw_report.is_structurally_valid is True
    assert raw_report.is_feasible is False
    assert raw_report.total_capacity_violations == 1

    # Repair should resolve the overload
    result = repair_quantum_sample(both_r1_bitstring, problem, encoding)

    assert result.status == PROVENANCE_CLASSICAL_REPAIRED
    assert result.repaired_assignment in ({"A": "R1", "B": "R2"}, {"A": "R2", "B": "R1"})
    # Since A->R1 + B->R2 costs 1 + 2 = 3, while A->R2 + B->R1 costs 5 + 5 = 10,
    # cost-aware repair must pick {"A": "R1", "B": "R2"}
    assert result.repaired_assignment == {"A": "R1", "B": "R2"}
    assert result.recalculated_objective == 3.0
    assert result.repair_distance == 2  # B moved from R1 to R2 (one bit 1->0, one bit 0->1)

    rep = validate_candidate_solution(problem, CandidateAssignment(assignment=result.repaired_assignment))
    assert rep.is_feasible is True
    assert rep.total_capacity_violations == 0


def test_ineligible_assignments_repair():
    """Ineligible assignments are strictly filtered out and repaired."""
    # Task A can only be assigned to R1.
    problem = _make_problem(eligibility={"A": ["R1"], "B": ["R1", "R2"]})
    encoding = encode_problem(problem)

    # For an assignment where A is assigned to R2 (ineligible)
    bad_assignment = {"A": "R2", "B": "R2"}
    result = repair_assignment(bad_assignment, problem, encoding)

    assert result.status == PROVENANCE_CLASSICAL_REPAIRED
    assert result.repaired_assignment["A"] == "R1"
    assert result.repaired_assignment["B"] == "R2"

    rep = validate_candidate_solution(problem, CandidateAssignment(assignment=result.repaired_assignment))
    assert rep.is_feasible is True


def test_unrepairable_instances():
    """Problems with mathematically impossible constraints terminate gracefully with REPAIR_FAILED."""
    # 2 tasks, physical capacities R1=1, R2=1 (total 2 >= 2 tasks).
    # However, eligibility forces both A and B to R1 only, so no feasible assignment exists.
    unrepairable_prob = ResourceAllocationProblem(
        problem_id="unrepairable_eligibility",
        problem_type="constrained_resource_allocation",
        tasks=["A", "B"],
        resources=["R1", "R2"],
        capacities={"R1": 1, "R2": 1},
        cost_matrix={
            "A": {"R1": 1.0, "R2": 2.0},
            "B": {"R1": 1.0, "R2": 2.0},
        },
        drop_enabled=False,
        task_eligibility={"A": ["R1"], "B": ["R1"]},
    )
    encoding = encode_problem(unrepairable_prob)
    zeros = "0" * encoding.num_logical_variables

    result = repair_quantum_sample(zeros, unrepairable_prob, encoding)
    assert result.status == PROVENANCE_REPAIR_FAILED
    assert result.repaired_assignment is None
    assert result.repair_distance is None
    assert result.recalculated_objective is None
    assert result.error_message is not None

    # When integrated into quantum_candidate, solver returns NO_FEASIBLE_SAMPLE with REPAIR_FAILED provenance
    res = quantum_candidate(unrepairable_prob, {
        "quantum_strategy": "fixed",
        "shots": 32,
        "enable_classical_repair": True,
    })
    assert res.solver_status == "NO_FEASIBLE_SAMPLE"
    assert res.metadata["provenance"] == PROVENANCE_REPAIR_FAILED
    assert res.metadata["repair_outcome"] == PROVENANCE_REPAIR_FAILED
    assert res.metadata["repaired_candidate_count"] == 0
    assert res.metadata["repaired_success_rate"] == 0.0


def test_deterministic_repair():
    """Repair is strictly deterministic: repeated calls produce identical results."""
    problem = quality_fixtures()[1]  # capacity_constrained fixture
    encoding = encode_problem(problem)
    invalid_bitstring = "0" * encoding.num_logical_variables

    res1 = repair_quantum_sample(invalid_bitstring, problem, encoding)
    res2 = repair_quantum_sample(invalid_bitstring, problem, encoding)

    assert res1.status == res2.status == PROVENANCE_CLASSICAL_REPAIRED
    assert res1.repaired_assignment == res2.repaired_assignment
    assert res1.repaired_bitstring == res2.repaired_bitstring
    assert res1.repair_distance == res2.repair_distance
    assert res1.recalculated_objective == res2.recalculated_objective
    assert res1.repair_steps == res2.repair_steps


def test_provenance_separation_and_metrics(monkeypatch):
    """Raw quantum samples and repaired candidates maintain strict provenance separation."""
    import qit_solver.quantum_search as search

    problem = quality_fixtures()[0]
    encoding = encode_problem(problem)

    # Decode known valid bitstrings
    raw_opt_assign = {"A": "R1", "B": "R2"}  # cost 2.0
    raw_sub_assign = {"A": "R2", "B": "R1"}  # cost 10.0
    opt_bitstring = assignment_to_bitstring(raw_opt_assign, encoding)
    sub_bitstring = assignment_to_bitstring(raw_sub_assign, encoding)
    invalid_bitstring = "0" * encoding.num_logical_variables

    # Monkeypatch pipeline to return:
    # 50 invalid shots, 40 sub-optimal raw feasible shots, 10 optimal raw feasible shots
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", lambda *a, **k: SimpleNamespace(
        backend_type="fake",
        counts={invalid_bitstring: 50, sub_bitstring: 40, opt_bitstring: 10},
    ))

    # 1. With repair disabled (default)
    cand_disabled = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100, "enable_classical_repair": False})
    assert cand_disabled.metadata["enable_classical_repair"] is False
    assert cand_disabled.metadata["provenance"] == PROVENANCE_RAW_QUANTUM_FEASIBLE
    assert cand_disabled.metadata["raw_feasible_shots"] == 50
    assert cand_disabled.metadata["raw_feasible_rate"] == 0.5
    assert cand_disabled.metadata["repaired_candidate_count"] == 0
    assert cand_disabled.metadata["repaired_success_rate"] == 0.0
    assert cand_disabled.metadata["best_raw_objective"] == 2.0
    assert cand_disabled.metadata["best_repaired_objective"] is None
    assert cand_disabled.metadata["classical_repair_execution_time"] == 0.0

    # 2. With repair enabled
    cand_enabled = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100, "enable_classical_repair": True})
    assert cand_enabled.metadata["enable_classical_repair"] is True
    # Raw metrics MUST be unchanged!
    assert cand_enabled.metadata["raw_feasible_shots"] == 50
    assert cand_enabled.metadata["raw_feasible_rate"] == 0.5
    assert cand_enabled.metadata["structurally_valid_samples"] == 50
    assert cand_enabled.metadata["independently_feasible_candidates"] == 50
    assert cand_enabled.metadata["best_raw_objective"] == 2.0

    # Repaired metrics MUST be separate!
    assert cand_enabled.metadata["repaired_candidate_count"] == 50
    assert cand_enabled.metadata["repaired_success_rate"] == 1.0  # 50 / 50 invalid shots repaired
    assert cand_enabled.metadata["best_repaired_objective"] == 2.0
    assert cand_enabled.metadata["classical_repair_execution_time"] > 0.0

    # When both raw opt (cost 2.0) and repaired (cost 2.0) are tied, raw is preserved as winner
    assert cand_enabled.metadata["provenance"] == PROVENANCE_RAW_QUANTUM_FEASIBLE


def test_provenance_when_only_repaired_is_feasible(monkeypatch):
    """When raw quantum samples yield 0 feasible candidates, repair provides CLASSICAL_REPAIRED candidate."""
    import qit_solver.quantum_search as search

    problem = quality_fixtures()[1]
    encoding = encode_problem(problem)
    invalid_bitstring = "0" * encoding.num_logical_variables

    # 100% invalid samples
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", lambda *a, **k: SimpleNamespace(
        backend_type="fake",
        counts={invalid_bitstring: 100},
    ))

    # Without repair: NO_FEASIBLE_SAMPLE
    cand_no_rep = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100, "enable_classical_repair": False})
    assert cand_no_rep.solver_status == "NO_FEASIBLE_SAMPLE"
    assert cand_no_rep.assignment == {}
    assert cand_no_rep.metadata["raw_feasible_shots"] == 0
    assert cand_no_rep.metadata["repaired_candidate_count"] == 0

    # With repair: CLASSICAL_REPAIRED candidate selected
    cand_rep = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100, "enable_classical_repair": True})
    assert cand_rep.solver_status == "SUCCESS"
    assert cand_rep.metadata["provenance"] == PROVENANCE_CLASSICAL_REPAIRED
    assert cand_rep.metadata["repair_outcome"] == PROVENANCE_CLASSICAL_REPAIRED
    assert cand_rep.metadata["repair_distance"] is not None and cand_rep.metadata["repair_distance"] > 0
    assert cand_rep.metadata["original_bitstring"] == invalid_bitstring
    assert cand_rep.metadata["repaired_bitstring"] is not None
    assert cand_rep.metadata["raw_feasible_shots"] == 0
    assert cand_rep.metadata["raw_feasible_rate"] == 0.0
    assert cand_rep.metadata["repaired_candidate_count"] == 100
    assert cand_rep.metadata["repaired_success_rate"] == 1.0

    # Validate candidate independently
    rep = validate_candidate_solution(problem, cand_rep)
    assert rep.is_structurally_valid is True
    assert rep.is_feasible is True
    assert rep.total_capacity_violations == 0


def test_raw_metrics_unchanged_on_real_simulation():
    """Running actual simulation with repair disabled vs enabled does not alter raw quantum metrics."""
    problem = quality_fixtures()[0]
    config_base = {"quantum_strategy": "fixed", "shots": 64, "seed": 20261025}

    res_disabled = quantum_candidate(problem, {**config_base, "enable_classical_repair": False})
    res_enabled = quantum_candidate(problem, {**config_base, "enable_classical_repair": True})

    # Exact equality of raw metrics
    assert res_disabled.metadata["total_shots"] == res_enabled.metadata["total_shots"]
    assert res_disabled.metadata["circuit_executions"] == res_enabled.metadata["circuit_executions"]
    assert res_disabled.metadata["structurally_valid_samples"] == res_enabled.metadata["structurally_valid_samples"]
    assert res_disabled.metadata["independently_feasible_candidates"] == res_enabled.metadata["independently_feasible_candidates"]
    assert res_disabled.metadata["feasible_sample_rate"] == res_enabled.metadata["feasible_sample_rate"]
    assert res_disabled.metadata["raw_feasible_shots"] == res_enabled.metadata["raw_feasible_shots"]
    assert res_disabled.metadata["raw_feasible_rate"] == res_enabled.metadata["raw_feasible_rate"]
    assert res_disabled.metadata["best_feasible_objective"] == res_enabled.metadata["best_raw_objective"]


def test_explicit_repair_validation():
    """enable_classical_repair type checks and defaults."""
    problem = quality_fixtures()[0]

    with pytest.raises(SolverExecutionError, match="enable_classical_repair must be a boolean"):
        quantum_candidate(problem, {"enable_classical_repair": "yes"})

    # Default is disabled
    res = quantum_candidate(problem, {"shots": 32, "quantum_strategy": "fixed"})
    assert res.metadata["enable_classical_repair"] is False


def test_existing_solver_compatibility():
    """Existing solver adapter and service calls remain fully functional."""
    problem = quality_fixtures()[0]

    # Adapter call without config
    adapter = QuantumLocalAdapter()
    res1 = adapter.solve(problem, {"shots": 32, "quantum_strategy": "fixed"})
    assert res1.solver_id == "quantum_local"
    assert res1.metadata["enable_classical_repair"] is False

    # Adapter call with repair enabled
    res2 = adapter.solve(problem, {"shots": 32, "quantum_strategy": "fixed", "enable_classical_repair": True})
    assert res2.solver_id == "quantum_local"
    assert res2.metadata["enable_classical_repair"] is True
    assert "repaired_candidate_count" in res2.metadata

    # Service-level solve
    res3 = solve(problem, solver_id="quantum_local", quantum_config={"shots": 32, "quantum_strategy": "fixed"})
    assert res3.solver_id == "quantum_local"
    assert res3.metadata["enable_classical_repair"] is False


def test_distance_priority_over_objective_cost():
    """Repair strictly minimizes Hamming distance first, even if a higher-distance state has much lower cost."""
    # Task A: R1 cost 1000.0, R2 cost 1.0.
    # Task B: R1 cost 1.0, R2 cost 1000.0.
    # Feasible:
    # 1. A->R1, B->R2: cost 2000.0, bitstring '1001' (q0=1, q1=0, q2=0, q3=1)
    # 2. A->R2, B->R1: cost 2.0, bitstring '0110' (q0=0, q1=1, q2=1, q3=0)
    problem = _make_problem(
        costs={
            "A": {"R1": 1000.0, "R2": 1.0},
            "B": {"R1": 1.0, "R2": 1000.0},
        }
    )
    encoding = encode_problem(problem)

    # Input bitstring '0001': q0 (A->R1) = 1, all other qubits = 0.
    # Distance to Assignment 1 ('1001'): Hamming dist = 1 (flip q3 from 0 to 1).
    # Distance to Assignment 2 ('0110'): Hamming dist = 3 (flip q0, q1, q2).
    #
    # An objective-minimizing repair would pick Assignment 2 (cost 2.0 vs 2000.0).
    # A minimum-distance repair MUST pick Assignment 1 (distance 1 vs 3), proving distance priority.
    bitstring = "0001"
    result = repair_quantum_sample(bitstring, problem, encoding)

    assert result.status == PROVENANCE_CLASSICAL_REPAIRED
    assert result.repair_distance == 1
    assert result.recalculated_objective == 2000.0
    assert result.repaired_assignment == {"A": "R1", "B": "R2"}
    assert result.repaired_bitstring == "1001"


def test_already_feasible_assignment_preserves_zero_distance():
    """Passing an already feasible assignment returns RAW_QUANTUM_FEASIBLE with 0 repair distance and 0 steps."""
    problem = _make_problem()
    encoding = encode_problem(problem)

    # Feasible assignment: A->R1, B->R2 -> bitstring '1001'
    assign = {"A": "R1", "B": "R2"}
    bitstring = assignment_to_bitstring(assign, encoding)

    result = repair_quantum_sample(bitstring, problem, encoding)

    assert result.status == PROVENANCE_RAW_QUANTUM_FEASIBLE
    assert result.repair_distance == 0
    assert result.repair_steps == 0
    assert result.repaired_assignment == assign
    assert result.repaired_bitstring == bitstring
    assert result.recalculated_objective == 3.0


def test_equal_distance_tie_breaking_cost_then_lexicographical():
    """When multiple feasible assignments have equal Hamming distance, cost breaks ties, then lexicographical."""
    # Case 1: Equal distance, different costs
    # Input has distance 2 to both assignments.
    # Assignment 1: cost 3.0. Assignment 2: cost 10.0.
    problem = _make_problem(
        costs={
            "A": {"R1": 1.0, "R2": 5.0},
            "B": {"R1": 5.0, "R2": 2.0},
        }
    )
    encoding = encode_problem(problem)
    all_ones = "1" * encoding.num_logical_variables
    # From all-ones (dist 2 to all 1-hot assignments):
    # Assignment 1 (A->R1, B->R2): cost 3.0. Assignment 2 (A->R2, B->R1): cost 10.0.
    res1 = repair_quantum_sample(all_ones, problem, encoding)
    assert res1.repair_distance == 2
    assert res1.recalculated_objective == 3.0
    assert res1.repaired_assignment == {"A": "R1", "B": "R2"}

    # Case 2: Equal distance, identical costs -> lexicographical tie-break
    problem_tie = _make_problem(
        costs={
            "A": {"R1": 5.0, "R2": 5.0},
            "B": {"R1": 5.0, "R2": 5.0},
        }
    )
    encoding_tie = encode_problem(problem_tie)
    # Feasible assignments:
    # 1. ("R1", "R2") -> cost 10.0
    # 2. ("R2", "R1") -> cost 10.0
    # Both have Hamming distance 2 from '1111'.
    # Lexicographically ("R1", "R2") < ("R2", "R1"), so ("R1", "R2") must be selected.
    res2 = repair_quantum_sample("1111", problem_tie, encoding_tie)
    assert res2.repair_distance == 2
    assert res2.recalculated_objective == 10.0
    assert res2.repaired_assignment == {"A": "R1", "B": "R2"}


def test_search_budget_exhaustion_does_not_claim_optimal_distance():
    """When the search node budget is exhausted before completion, repair fails closed without claiming distance."""
    # 3-task problem
    problem = ResourceAllocationProblem(
        problem_id="budget_exhaust_test",
        problem_type="constrained_resource_allocation",
        tasks=["A", "B", "C"],
        resources=["R1", "R2"],
        capacities={"R1": 2, "R2": 2},
        cost_matrix={
            "A": {"R1": 1.0, "R2": 2.0},
            "B": {"R1": 3.0, "R2": 4.0},
            "C": {"R1": 5.0, "R2": 6.0},
        },
        drop_enabled=False,
    )
    encoding = encode_problem(problem)
    zeros = "0" * encoding.num_logical_variables

    # Setting max_search_nodes = 1 forces search abort at the first node
    result = repair_quantum_sample(zeros, problem, encoding, max_search_nodes=1)

    assert result.status == PROVENANCE_REPAIR_FAILED
    assert result.repaired_assignment is None
    assert result.repair_distance is None
    assert result.recalculated_objective is None
    assert result.repaired_bitstring is None
    assert result.error_message is not None
    assert "budget" in result.error_message.lower()


def test_exhaustive_small_instance_ground_truth_comparison():
    """Exhaustively verify repair results against an independent brute-force search over all feasible assignments."""
    import itertools

    problem = ResourceAllocationProblem(
        problem_id="ground_truth_3task",
        problem_type="constrained_resource_allocation",
        tasks=["T1", "T2", "T3"],
        resources=["R1", "R2"],
        capacities={"R1": 1, "R2": 2},
        cost_matrix={
            "T1": {"R1": 2.0, "R2": 4.0, "DROP": 15.0},
            "T2": {"R1": 7.0, "R2": 1.0, "DROP": 15.0},
            "T3": {"R1": 3.0, "R2": 5.0, "DROP": 12.0},
        },
        drop_enabled=True,
        drop_option="DROP",
    )
    encoding = encode_problem(problem)
    tasks = list(problem.tasks)

    # 1. Independent ground-truth enumeration of ALL feasible assignments
    options = [problem.get_eligible_options(t) for t in tasks]
    all_feasible = []
    for choice in itertools.product(*options):
        assign = dict(zip(tasks, choice))
        val = validate_candidate_solution(problem, CandidateAssignment(assignment=assign))
        if val.is_feasible and val.is_structurally_valid:
            bitstr = assignment_to_bitstring(assign, encoding)
            all_feasible.append((assign, bitstr, val.recalculated_objective))

    assert len(all_feasible) > 0

    # 2. Test a comprehensive collection of bitstrings (all-zero, all-one, various patterns)
    test_bitstrings = [
        "0" * encoding.num_logical_variables,
        "1" * encoding.num_logical_variables,
        "101010101",
        "000000001",
        "100000000",
        "010010010",
        "111000111",
        "000111000",
    ]

    for bitstring in test_bitstrings:
        # Ground-truth oracle selection:
        # Order by (Hamming distance, round(cost, 9), assignment_tuple)
        scored = []
        for assign, cand_b, cost in all_feasible:
            dist = bitstring_hamming_distance(bitstring, cand_b)
            key = (dist, round(cost, 9), tuple(assign[t] for t in tasks))
            scored.append((key, assign, cand_b, cost))

        scored.sort()
        best_expected_key, best_expected_assign, best_expected_b, best_expected_cost = scored[0]

        result = repair_quantum_sample(bitstring, problem, encoding)

        assert result.status in (PROVENANCE_CLASSICAL_REPAIRED, PROVENANCE_RAW_QUANTUM_FEASIBLE)
        assert result.repair_distance == best_expected_key[0]
        assert result.recalculated_objective == best_expected_cost
        assert result.repaired_assignment == best_expected_assign
        assert result.repaired_bitstring == best_expected_b


def test_repaired_candidates_never_appear_in_raw_quantum_success(monkeypatch):
    """When repair produces a candidate, raw quantum metrics must strictly reflect 0 raw successes."""
    import qit_solver.quantum_search as search

    problem = _make_problem()
    encoding = encode_problem(problem)
    invalid_sample = "0" * encoding.num_logical_variables

    # 100 invalid shots
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", lambda *a, **k: SimpleNamespace(
        backend_type="mock_sim",
        counts={invalid_sample: 100},
    ))

    cand = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100, "enable_classical_repair": True})

    # Solver returns success via repaired candidate
    assert cand.solver_status == "SUCCESS"
    assert cand.metadata["provenance"] == PROVENANCE_CLASSICAL_REPAIRED
    assert cand.metadata["repair_outcome"] == PROVENANCE_CLASSICAL_REPAIRED
    assert cand.metadata["repaired_candidate_count"] == 100
    assert cand.metadata["repaired_success_rate"] == 1.0
    assert cand.metadata["best_repaired_objective"] is not None

    # BUT raw quantum metrics MUST strictly be zero!
    assert cand.metadata["raw_feasible_shots"] == 0
    assert cand.metadata["raw_feasible_rate"] == 0.0
    assert cand.metadata["structurally_valid_samples"] == 0
    assert cand.metadata["independently_feasible_candidates"] == 0
    assert cand.metadata["best_raw_objective"] is None
    assert cand.metadata["best_feasible_objective"] is None

