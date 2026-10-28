"""Automated tests for QIT Solver Task 4: Quantum Candidate Adapter & Local Quantum Pipeline."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any, Dict, Optional
from unittest.mock import patch

import pytest

from qit_solver.adapter import (
    ClassicalHeuristicAdapter,
    ExactReferenceAdapter,
    QuantumLocalAdapter,
    SolverAdapter,
    SolverCapability,
)
from qit_solver.competition import (
    CandidatePool,
    CandidateRecord,
    CompetitionResult,
    SOLVER_PRIORITY,
    select_best_valid_candidate,
)
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    DEFAULT_QUANTUM_MAX_QUBITS,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.exceptions import (
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.execution_plan import ExecutionPlan, build_execution_plan
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    QuantumEncoding,
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)
from qit_solver.quantum_execution import (
    QuantumSamplingResult,
    execute_local_quantum_pipeline,
)
from qit_solver.registry import SolverRegistry, create_default_registry
from qit_solver.service import (
    SolverResult,
    solve,
    solve_competition,
    validate_and_record_candidate,
)
from qit_solver.validator import (
    OBJECTIVE_INTEGRITY_MATCH,
    OBJECTIVE_INTEGRITY_MISMATCH,
    CandidateAssignment,
    ValidationReport,
    validate_candidate_solution,
)


def make_small_problem(drop_enabled: bool = True) -> ResourceAllocationProblem:
    """Create a small 2-task, 2-resource problem (6 logical qubits with DROP, 4 qubits without)."""
    return ResourceAllocationProblem(
        problem_id="small_2t2r",
        problem_type="constrained_resource_allocation",
        tasks=["T0", "T1"],
        resources=["R1", "R2"],
        capacities={"R1": 1, "R2": 1},
        cost_matrix={
            "T0": {"R1": 1.0, "R2": 3.0, "DROP": 10.0},
            "T1": {"R1": 2.0, "R2": 1.0, "DROP": 10.0},
        },
        drop_enabled=drop_enabled,
    )


def make_oversized_problem() -> ResourceAllocationProblem:
    """Create a problem requiring 20 logical qubits (exceeding default 16 qubit limit)."""
    tasks = [f"T{i}" for i in range(5)]
    resources = [f"R{j}" for j in range(3)]
    # With DROP: 4 options * 5 tasks = 20 logical variables
    return ResourceAllocationProblem(
        problem_id="oversized_5t3r",
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=resources,
        capacities={r: 2 for r in resources},
        cost_matrix={t: {r: 2.0 for r in resources + ["DROP"]} for t in tasks},
        drop_enabled=True,
    )


# 1. quantum_local implements SolverAdapter
def test_1_quantum_local_implements_solver_adapter():
    adapter = QuantumLocalAdapter()
    assert isinstance(adapter, SolverAdapter)
    assert adapter.solver_id == QUANTUM_LOCAL_SOLVER_ID


# 2. registry resolves quantum_local
def test_2_registry_resolves_quantum_local():
    reg = create_default_registry()
    assert reg.has(QUANTUM_LOCAL_SOLVER_ID)
    adapter = reg.get(QUANTUM_LOCAL_SOLVER_ID)
    assert adapter.solver_id == QUANTUM_LOCAL_SOLVER_ID
    assert isinstance(adapter, QuantumLocalAdapter)


# 3. quantum capability accepts supported small instance
def test_3_quantum_capability_accepts_small_instance():
    prob = make_small_problem()
    adapter = QuantumLocalAdapter(max_qubits=16)
    cap = adapter.can_solve(prob)
    assert cap.can_solve is True
    assert cap.reason is None


# 4. quantum capability rejects oversized instance
def test_4_quantum_capability_rejects_oversized_instance():
    prob = make_oversized_problem()
    adapter = QuantumLocalAdapter(max_qubits=16)
    cap = adapter.can_solve(prob)
    assert cap.can_solve is False
    assert "exceeding quantum-local capability limit" in cap.reason
    assert "20 logical qubits" in cap.reason


# 5. encoding is deterministic
def test_5_encoding_is_deterministic():
    prob = make_small_problem()
    enc1 = encode_problem(prob)
    enc2 = encode_problem(prob)
    assert enc1.to_dict() == enc2.to_dict()
    assert enc1.num_logical_variables == 6
    assert enc1.var_map == enc2.var_map


# 6. variable mapping is deterministic
def test_6_variable_mapping_is_deterministic():
    prob = make_small_problem()
    enc = encode_problem(prob)
    # Tasks: T0, T1; options: DROP, R1, R2 sorted
    expected_mapping = [
        ("T0", "DROP"),
        ("T0", "R1"),
        ("T0", "R2"),
        ("T1", "DROP"),
        ("T1", "R1"),
        ("T1", "R2"),
    ]
    assert enc.var_map == expected_mapping


# 7. DROP encoding works
def test_7_drop_encoding_works():
    prob = make_small_problem(drop_enabled=True)
    enc = encode_problem(prob)
    assert enc.drop_enabled is True
    assert any(opt == "DROP" for _, opt in enc.var_map)
    assert enc.num_logical_variables == 6


# 8. DROP-disabled encoding works
def test_8_drop_disabled_encoding_works():
    prob = make_small_problem(drop_enabled=False)
    enc = encode_problem(prob)
    assert enc.drop_enabled is False
    assert not any(opt == "DROP" for _, opt in enc.var_map)
    assert enc.num_logical_variables == 4


# 9. capacity constraints represented
def test_9_capacity_constraints_represented():
    prob = make_small_problem()
    enc = encode_problem(prob)
    _, _, _, H_cap = build_hamiltonian(prob, enc)
    # H_cap must contain non-zero terms representing collisions on R1 and R2
    assert len(H_cap) > 1
    # Check energy of collision: both tasks assigned to R1:
    # T0 on R1 (q=1), T1 on R1 (q=4) -> bitstring with bits 1 and 4 set: |q5 q4 q3 q2 q1 q0> = 010010
    # Qiskit bitstring order is |q5...q0| = 010010
    collision_bitstr = "010010"
    energy = evaluate_bitstring_energy(collision_bitstr, prob, enc)
    # Cost = 1.0 (T0 on R1) + 2.0 (T1 on R1) = 3.0
    # Struct = 0 (each task has exactly 1 option)
    # Cap = 10.0 (1 capacity collision on R1)
    # Total energy = 13.0
    assert energy == pytest.approx(13.0)


# 10. assignment constraints represented
def test_10_assignment_constraints_represented():
    prob = make_small_problem()
    enc = encode_problem(prob)
    _, _, H_struct, _ = build_hamiltonian(prob, enc)
    assert len(H_struct) > 1
    # Violate assignment constraint: T0 has 0 options, T1 has 2 options
    # bitstring: q0=0, q1=0, q2=0 (T0 has 0), q3=1, q4=1, q5=0 (T1 has 2)
    # reversed bits: [0, 0, 0, 1, 1, 0] -> bitstring "011000"
    violating_bitstr = "011000"
    energy = evaluate_bitstring_energy(violating_bitstr, prob, enc)
    # Struct penalty = (0 - 1)^2 + (2 - 1)^2 = 1 + 1 = 2 -> 2 * 15 = 30
    assert energy >= 30.0


# 11. decoder reconstructs known valid assignment
def test_11_decoder_reconstructs_valid_assignment():
    prob = make_small_problem()
    enc = encode_problem(prob)
    # Assignment: T0 -> R1 (q1=1), T1 -> R2 (q5=1)
    # reversed bits: [0, 1, 0, 0, 0, 1] -> bitstring "100010"
    bitstr = "100010"
    decoded = decode_quantum_sample(bitstr, prob, enc)
    assert decoded == {"T0": "R1", "T1": "R2"}


# 12. malformed state rejected
def test_12_malformed_state_rejected():
    prob = make_small_problem()
    enc = encode_problem(prob)
    # All zeros (no tasks assigned)
    assert decode_quantum_sample("000000", prob, enc) is None
    # Multiple options for T0 (q0=1, q1=1)
    assert decode_quantum_sample("000011", prob, enc) is None


# 13. quantum adapter does not call exact solver
# 14. quantum adapter does not call classical heuristic
# 15. quantum adapter does not query known optimum
# (Mandatory Anti-Fake Test)
def test_13_14_15_mandatory_anti_fake_test():
    prob = make_small_problem()
    adapter = QuantumLocalAdapter()

    with patch("qit_solver.exact_reference.solve_exact_reference", side_effect=AssertionError("FORBIDDEN: Exact called")):
        with patch("qit_solver.classical_heuristic.solve_classical_heuristic", side_effect=AssertionError("FORBIDDEN: Heuristic called")):
            cand = adapter.solve(prob, config={"shots": 200, "seed": 42})

    assert cand.solver_id == QUANTUM_LOCAL_SOLVER_ID
    assert cand.solver_status == "SUCCESS"
    assert cand.assignment is not None
    assert len(cand.assignment) == 2


# 16. local quantum execution is bounded
def test_16_local_quantum_execution_is_bounded():
    prob = make_oversized_problem()
    adapter = QuantumLocalAdapter(max_qubits=16)
    cand = adapter.solve(prob)
    assert cand.solver_status == "INCAPABLE"
    assert cand.assignment == {}
    assert "exceeding quantum-local capability limit" in cand.metadata["error"]


# 17. local execution returns structured sampling metadata
def test_17_local_execution_returns_structured_sampling_metadata():
    prob = make_small_problem()
    adapter = QuantumLocalAdapter()
    cand = adapter.solve(prob, config={"shots": 500, "seed": 123})
    meta = cand.metadata
    assert meta is not None
    assert meta["backend_type"] == "AerSimulator (local ideal statevector)"
    assert meta["strategy_id"] == "qaoa_p1"
    assert meta["encoding_version"] == "qit-one-hot-direct/1.0.0"
    assert meta["num_tasks"] == 2
    assert meta["num_resources"] == 2
    assert meta["num_logical_variables"] == 6
    assert meta["drop_enabled"] is True
    assert meta["shots"] == 500
    assert meta["seed"] == 123
    assert meta["distinct_states_count"] > 0
    assert isinstance(meta["selected_bitstring"], str)
    assert meta["selected_sample_count"] > 0
    assert meta["selected_probability"] > 0.0


# 18. repeated deterministic configuration gives reproducible result
def test_18_reproducible_result_with_same_seed():
    prob = make_small_problem()
    adapter = QuantumLocalAdapter()
    res1 = adapter.solve(prob, config={"shots": 500, "seed": 42})
    res2 = adapter.solve(prob, config={"shots": 500, "seed": 42})
    assert res1.assignment == res2.assignment
    assert res1.solver_reported_objective == res2.solver_reported_objective
    assert res1.metadata["selected_bitstring"] == res2.metadata["selected_bitstring"]
    assert res1.metadata["selected_sample_count"] == res2.metadata["selected_sample_count"]


# 19. quantum candidate passes same independent validator
def test_19_quantum_candidate_passes_same_independent_validator():
    prob = make_small_problem()
    adapter = QuantumLocalAdapter()
    cand = adapter.solve(prob, config={"shots": 500, "seed": 42})
    report = validate_candidate_solution(prob, cand)
    assert report.is_structurally_valid is True
    assert report.is_feasible is True
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 2.0


# 20. false quantum objective rejected
# (Mandatory Validation Test)
def test_20_false_quantum_objective_rejected():
    prob = make_small_problem()
    fake_cand = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},
        solver_reported_objective=1.0,  # False objective, true is 2.0
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",
    )
    report = validate_candidate_solution(prob, fake_cand)
    assert report.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH

    rec = validate_and_record_candidate(prob, fake_cand)
    assert rec.is_accepted is False
    assert "Objective integrity mismatch" in rec.rejection_reason

    with pytest.raises(SolutionValidationError, match="failed independent objective integrity validation"):
        solve(prob, solver_id=QUANTUM_LOCAL_SOLVER_ID, candidate=fake_cand)


# 21. infeasible quantum candidate cannot win
def test_21_infeasible_quantum_candidate_cannot_win():
    prob = make_small_problem()
    # Infeasible candidate: both tasks on R1 (capacity is 1)
    infeasible_cand = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R1"},
        solver_reported_objective=3.0,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",
    )
    report = validate_candidate_solution(prob, infeasible_cand)
    assert report.is_feasible is False
    rec = validate_and_record_candidate(prob, infeasible_cand)
    assert rec.is_accepted is False


# 22. malformed quantum candidate cannot win
def test_22_malformed_quantum_candidate_cannot_win():
    prob = make_small_problem()
    malformed_cand = CandidateAssignment(
        assignment={},  # empty
        solver_reported_objective=None,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="INVALID_SAMPLE",
    )
    report = validate_candidate_solution(prob, malformed_cand)
    assert report.is_structurally_valid is False
    rec = validate_and_record_candidate(prob, malformed_cand)
    assert rec.is_accepted is False


# 23. quantum SUCCESS cannot override validation failure
def test_23_quantum_success_cannot_override_validation():
    prob = make_small_problem()
    bad_cand = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R1"},  # Infeasible
        solver_reported_objective=3.0,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",  # Claims SUCCESS!
    )
    rec = validate_and_record_candidate(prob, bad_cand)
    assert rec.solver_status == "SUCCESS"
    assert rec.is_accepted is False
    assert "Feasibility validation failed" in rec.rejection_reason


# 24. explicit quantum_local invocation works
def test_24_explicit_quantum_local_invocation():
    prob = make_small_problem()
    result = solve(prob, solver_id=QUANTUM_LOCAL_SOLVER_ID)
    assert result.solver_id == QUANTUM_LOCAL_SOLVER_ID
    assert result.is_feasible is True
    assert result.validation_status == "VALID"
    assert result.recalculated_objective == 2.0


# 25. CLI --solver quantum_local works
def test_25_cli_solver_quantum_local(tmp_path):
    prob = make_small_problem()
    prob_file = tmp_path / "prob.json"
    prob_file.write_text(json.dumps(prob.to_dict()))

    cmd = [
        sys.executable,
        "-m",
        "qit_solver",
        "solve",
        str(prob_file),
        "--solver",
        QUANTUM_LOCAL_SOLVER_ID,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, f"Stderr: {proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["solver_id"] == QUANTUM_LOCAL_SOLVER_ID
    assert data["is_feasible"] is True
    assert data["recalculated_objective"] == 2.0


# 26. quantum-inclusive comparison executes quantum on supported instance
def test_26_quantum_inclusive_comparison_executes_quantum():
    prob = make_small_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)
    assert QUANTUM_LOCAL_SOLVER_ID in comp_res.execution_plan.solvers_to_execute
    solver_ids = [c.solver_id for c in comp_res.candidates]
    assert EXACT_REFERENCE_SOLVER_ID in solver_ids
    assert CLASSICAL_HEURISTIC_SOLVER_ID in solver_ids
    assert QUANTUM_LOCAL_SOLVER_ID in solver_ids


# 27. exact/classical/quantum candidates all use same validation boundary
def test_27_all_candidates_use_same_validation_boundary():
    prob = make_small_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)
    for c in comp_res.candidates:
        assert c.validation_report is not None
        assert c.validation_report.validation_status == "VALID"
        assert c.objective_integrity_status == OBJECTIVE_INTEGRITY_MATCH
        assert c.is_accepted is True


# 28. competition winner uses recalculated objective
def test_28_winner_uses_recalculated_objective():
    prob = make_small_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)
    assert comp_res.winner_recalculated_objective == 2.0
    assert comp_res.winner_solver is not None


# 29. quantum candidate can legitimately win if it has lowest validated objective
def test_29_quantum_candidate_can_win():
    prob = make_small_problem()
    # Injected candidate competition where quantum produces best objective
    c_exact = CandidateAssignment(
        assignment={"T0": "R2", "T1": "R1"},  # Cost: 3 + 2 = 5.0
        solver_reported_objective=5.0,
        solver_id=EXACT_REFERENCE_SOLVER_ID,
        solver_status="OPTIMAL",
    )
    c_heur = CandidateAssignment(
        assignment={"T0": "DROP", "T1": "DROP"},  # Cost: 10 + 10 = 20.0
        solver_reported_objective=20.0,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
        solver_status="SUCCESS",
    )
    c_quant = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},  # Cost: 1 + 1 = 2.0 (Best!)
        solver_reported_objective=2.0,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",
    )
    comp_res = solve_competition(
        prob,
        requested_mode=COMPARE_MODE,
        candidate_pool_injected=[c_exact, c_heur, c_quant],
    )
    assert comp_res.winner_solver == QUANTUM_LOCAL_SOLVER_ID
    assert comp_res.winner_recalculated_objective == 2.0


# 30. quantum candidate legitimately loses when another candidate has lower objective
def test_30_quantum_candidate_legitimately_loses():
    prob = make_small_problem()
    c_exact = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},  # Cost: 2.0 (Best)
        solver_reported_objective=2.0,
        solver_id=EXACT_REFERENCE_SOLVER_ID,
        solver_status="OPTIMAL",
    )
    c_quant = CandidateAssignment(
        assignment={"T0": "R2", "T1": "R1"},  # Cost: 5.0 (Worse)
        solver_reported_objective=5.0,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",
    )
    comp_res = solve_competition(
        prob,
        requested_mode=COMPARE_MODE,
        candidate_pool_injected=[c_exact, c_quant],
    )
    assert comp_res.winner_solver == EXACT_REFERENCE_SOLVER_ID
    assert comp_res.winner_recalculated_objective == 2.0


# 31. equal objective uses deterministic tie priority
def test_31_equal_objective_deterministic_tie_priority():
    prob = make_small_problem()
    # All produce same objective 2.0
    c_exact = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},
        solver_reported_objective=2.0,
        solver_id=EXACT_REFERENCE_SOLVER_ID,
        solver_status="OPTIMAL",
    )
    c_heur = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},
        solver_reported_objective=2.0,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
        solver_status="SUCCESS",
    )
    c_quant = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2"},
        solver_reported_objective=2.0,
        solver_id=QUANTUM_LOCAL_SOLVER_ID,
        solver_status="SUCCESS",
    )
    # 1. exact vs heuristic vs quantum -> exact wins
    res1 = solve_competition(prob, candidate_pool_injected=[c_quant, c_heur, c_exact])
    assert res1.winner_solver == EXACT_REFERENCE_SOLVER_ID

    # 2. heuristic vs quantum -> heuristic wins
    res2 = solve_competition(prob, candidate_pool_injected=[c_quant, c_heur])
    assert res2.winner_solver == CLASSICAL_HEURISTIC_SOLVER_ID


# 32. oversized quantum solver is skipped in quantum-inclusive competition
def test_32_oversized_quantum_skipped_in_comparison():
    prob = make_oversized_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)
    assert QUANTUM_LOCAL_SOLVER_ID in comp_res.execution_plan.skipped_solvers
    assert QUANTUM_LOCAL_SOLVER_ID not in comp_res.execution_plan.solvers_to_execute
    assert "exceeding quantum-local capability limit" in comp_res.execution_plan.skipped_solvers[QUANTUM_LOCAL_SOLVER_ID]


# 33. oversized quantum capability does not prevent classical winner
def test_33_oversized_quantum_does_not_prevent_classical_winner():
    prob = make_oversized_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)
    assert comp_res.winner_solver in (EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID)
    assert comp_res.winner_assignment is not None
    assert comp_res.winner_recalculated_objective is not None


# 34. existing compare mode without quantum remains compatible
def test_34_existing_compare_mode_compatible():
    prob = make_small_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=False)
    assert QUANTUM_LOCAL_SOLVER_ID not in comp_res.execution_plan.solvers_to_execute
    assert comp_res.candidate_count == 2
    solver_ids = [c.solver_id for c in comp_res.candidates]
    assert set(solver_ids) == {EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID}


# 35. default auto behavior routes to CP-SAT (or exact_reference when prefer_cp_sat=False) and never quantum_local
def test_35_default_auto_behavior_unchanged():
    prob = make_small_problem()
    result = solve(prob, solver_id=AUTO_SOLVER_ID)
    assert result.solver_id == CP_SAT_SOLVER_ID
    assert result.solver_id != QUANTUM_LOCAL_SOLVER_ID

    fallback = solve(prob, solver_id=AUTO_SOLVER_ID, prefer_cp_sat=False)
    assert fallback.solver_id == EXACT_REFERENCE_SOLVER_ID


# 36. exact safety guard remains unchanged
def test_36_exact_safety_guard_unchanged():
    prob = make_oversized_problem()
    with pytest.raises(SolverExecutionError, match="Accidental massive exhaustive enumeration prevented"):
        solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID, safety_guard=10)


# Mandatory Competition Proof Test
def test_mandatory_competition_proof():
    prob = make_small_problem()
    comp_res = solve_competition(prob, requested_mode=COMPARE_MODE, include_quantum=True)

    records = {c.solver_id: c for c in comp_res.candidates}
    assert EXACT_REFERENCE_SOLVER_ID in records
    assert CLASSICAL_HEURISTIC_SOLVER_ID in records
    assert QUANTUM_LOCAL_SOLVER_ID in records

    for sid, rec in records.items():
        assert rec.solver_id == sid
        assert rec.solver_reported_objective is not None
        assert rec.recalculated_objective is not None
        assert rec.validation_report is not None
        assert rec.validation_report.validation_status == "VALID"
        assert rec.is_accepted is True

    assert comp_res.winner_solver is not None
    assert comp_res.winner_recalculated_objective == 2.0
    # Winner must match one of the accepted candidates with that recalculated objective
    winner_rec = records[comp_res.winner_solver]
    assert winner_rec.recalculated_objective == comp_res.winner_recalculated_objective
