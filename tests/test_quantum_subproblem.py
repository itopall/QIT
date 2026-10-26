"""Comprehensive unit tests for TASK_OPT_15B Quantum Subproblem Adapter.

Validates:
- Encoding correctness
- Qubit-count ceiling (<= 16 qubits)
- Task-count ceiling (<= 4 tasks)
- Shot-budget accounting (default 1024 shots)
- Bitstring decoding
- Constraint preservation (residual capacity, eligibility, DROP)
- Objective integrity (energy vs classical validator)
- Full-solution reintegration and delta consistency
- Deterministic seeds
- Failure handling
- Comparison with classical controls (enumeration and CP-SAT)
- Separate repair mode and classical random control
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
import pytest

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.decomposition import (
    extract_neighborhood,
    reintegrate_neighborhood,
    select_neighborhoods,
    solve_subproblem_cp_sat,
    solve_subproblem_enumeration,
    solve_subproblem_qaoa,
)
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import (
    ResourceAllocationProblem,
    parse_problem_dict,
)
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)
from qit_solver.quantum_subproblem import (
    MAX_SUBPROBLEM_QUBITS,
    MAX_SUBPROBLEM_TASKS,
    solve_subproblem_qaoa as direct_solve_subproblem_qaoa,
)
from qit_solver.random_search import random_candidate
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
N25_INSTANCE_PATH = (
    REPO_ROOT
    / "reports"
    / "task_opt_14a"
    / "candidates"
    / "ra_adv_cyclic_permutation_trap_n025_s20261201.json"
)


@pytest.fixture
def sample_problem():
    with open(N25_INSTANCE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return parse_problem_dict(data)


@pytest.fixture
def feasible_incumbent(sample_problem):
    res = solve_classical_heuristic(sample_problem)
    return dict(res.assignment)


@pytest.fixture
def sample_neighborhood(sample_problem, feasible_incumbent):
    tuples = select_neighborhoods(
        sample_problem,
        feasible_incumbent,
        policy="cross_resource_diverse",
        budget=1,
        seed=20261501,
    )
    return extract_neighborhood(sample_problem, feasible_incumbent, tuples[0])


def test_subproblem_encoding_correctness(sample_neighborhood):
    """Verify subproblem encoding produces at most 16 logical qubits and valid mapping."""
    sub = sample_neighborhood.subproblem
    enc = encode_problem(sub)

    assert enc.num_tasks == 4
    assert enc.num_resources == 3
    assert enc.num_logical_variables <= MAX_SUBPROBLEM_QUBITS
    assert len(enc.var_map) == enc.num_logical_variables

    # Verify every qubit maps to an eligible task and option
    for q, (t, opt) in enumerate(enc.var_map):
        assert t in sub.tasks
        assert opt in sub.get_eligible_options(t)


def test_subproblem_task_count_ceiling(sample_problem, feasible_incumbent):
    """Verify quantum subproblem adapter strictly enforces maximum 4 tasks ceiling."""
    # A dummy neighborhood object with 5 tasks
    from qit_solver.decomposition import NeighborhoodSubproblem

    sub_5 = NeighborhoodSubproblem(
        parent_problem_id=sample_problem.problem_id,
        selected_tasks=("T01", "T02", "T03", "T04", "T05"),
        frozen_tasks=tuple(sample_problem.tasks[5:]),
        frozen_assignments={},
        frozen_resource_usage={},
        residual_capacities=sample_problem.capacities,
        subproblem=sample_problem,
        incumbent_sub_assignment={},
        incumbent_sub_objective=100.0,
    )
    with pytest.raises(SolverExecutionError, match="strictly limited to at most 4 tasks"):
        solve_subproblem_qaoa(sub_5)


def test_subproblem_qubit_count_ceiling(sample_neighborhood):
    """Verify quantum adapter rejects instances with > 16 logical qubits."""
    # Mock a problem with 5 resources on 4 tasks -> 20 logical qubits
    sub = sample_neighborhood.subproblem
    big_cost = {t: {f"R{i}": 1.0 for i in range(5)} for t in sub.tasks}
    big_prob = ResourceAllocationProblem(
        problem_id="too_many_qubits",
        problem_type="constrained_resource_allocation",
        tasks=list(sub.tasks),
        resources=[f"R{i}" for i in range(5)],
        capacities={f"R{i}": 2 for i in range(5)},
        cost_matrix=big_cost,
        drop_enabled=False,
    )
    from qit_solver.decomposition import NeighborhoodSubproblem

    sub_big = NeighborhoodSubproblem(
        parent_problem_id="too_many_qubits",
        selected_tasks=sample_neighborhood.selected_tasks,
        frozen_tasks=sample_neighborhood.frozen_tasks,
        frozen_assignments=sample_neighborhood.frozen_assignments,
        frozen_resource_usage=sample_neighborhood.frozen_resource_usage,
        residual_capacities={f"R{i}": 2 for i in range(5)},
        subproblem=big_prob,
        incumbent_sub_assignment=sample_neighborhood.incumbent_sub_assignment,
        incumbent_sub_objective=10.0,
    )
    with pytest.raises(SolverExecutionError, match="exceeding ceiling of 16 qubits"):
        solve_subproblem_qaoa(sub_big)


def test_subproblem_shot_budget_accounting(sample_neighborhood):
    """Verify total shot accounting over parameter grid and enforcement of 1024 shot ceiling."""
    # 1. Default parameter search: 4 configs * 256 shots = 1024 shots
    res = solve_subproblem_qaoa(sample_neighborhood)
    assert res.metadata["total_shots"] == 1024
    assert res.metadata["parameter_configurations_evaluated"] == 4
    assert res.metadata["shots_per_configuration"] == 256

    # 2. Fixed strategy: 1 config * 1024 shots = 1024 shots
    res_fixed = solve_subproblem_qaoa(
        sample_neighborhood,
        config={"quantum_strategy": "fixed", "shots": 1024},
    )
    assert res_fixed.metadata["total_shots"] == 1024
    assert res_fixed.metadata["parameter_configurations_evaluated"] == 1

    # 3. Exceeding 1024 shots raises SolverExecutionError
    with pytest.raises(SolverExecutionError, match="exceeds maximum allowed ceiling"):
        solve_subproblem_qaoa(
            sample_neighborhood,
            config={"quantum_strategy": "parameter_search", "shots": 512},  # 4 * 512 = 2048 > 1024
        )


def test_subproblem_bitstring_decoding(sample_neighborhood):
    """Verify bitstring decoding correctly maps one-hot bitstrings and rejects non-one-hot."""
    sub = sample_neighborhood.subproblem
    enc = encode_problem(sub)

    # Valid one-hot assignment
    target_assign = sample_neighborhood.incumbent_sub_assignment
    bits = [0] * enc.num_logical_variables
    for q, (t, opt) in enumerate(enc.var_map):
        if target_assign[t] == opt:
            bits[q] = 1
    valid_bitstring = "".join(str(b) for b in reversed(bits))

    decoded = decode_quantum_sample(valid_bitstring, sub, enc)
    assert decoded == target_assign

    # Invalid: task 0 has two active bits (weight 2)
    invalid_bits = list(bits)
    t0_qubits = [q for q, (t, _) in enumerate(enc.var_map) if t == sub.tasks[0]]
    if len(t0_qubits) >= 2:
        invalid_bits[t0_qubits[0]] = 1
        invalid_bits[t0_qubits[1]] = 1
        inv_bitstr = "".join(str(b) for b in reversed(invalid_bits))
        assert decode_quantum_sample(inv_bitstr, sub, enc) is None

    # Invalid: task 0 has zero active bits
    zero_bits = list(bits)
    for q in t0_qubits:
        zero_bits[q] = 0
    zero_bitstr = "".join(str(b) for b in reversed(zero_bits))
    assert decode_quantum_sample(zero_bitstr, sub, enc) is None


def test_subproblem_objective_integrity_and_constraint_preservation(sample_neighborhood):
    """Verify Hamiltonian energy bit-for-bit matches classical validator on all feasible states."""
    sub = sample_neighborhood.subproblem
    enc = encode_problem(sub)

    options = [sub.get_eligible_options(t) for t in sub.tasks]
    all_states = list(itertools.product(*options))

    feasible_count = 0
    infeasible_count = 0

    for combo in all_states:
        assign = {sub.tasks[i]: combo[i] for i in range(4)}
        cand = CandidateAssignment(assignment=assign, solver_reported_objective=None, solver_id="test")
        val = validate_candidate_solution(sub, cand)

        # Build bitstring
        bits = [0] * enc.num_logical_variables
        for q, (t, opt) in enumerate(enc.var_map):
            if assign[t] == opt:
                bits[q] = 1
        bitstr = "".join(str(b) for b in reversed(bits))
        energy = evaluate_bitstring_energy(bitstr, sub, enc)

        if val.is_feasible:
            assert abs(energy - val.recalculated_objective) < 1e-9
            feasible_count += 1
        else:
            cost_only = sum(sub.get_cost(t, assign[t]) for t in sub.tasks)
            assert energy > cost_only
            infeasible_count += 1

    assert feasible_count > 0
    assert infeasible_count > 0
    assert feasible_count + infeasible_count == len(all_states)


def test_subproblem_deterministic_seeds(sample_neighborhood):
    """Verify identical random seeds produce identical sampling counts and metadata."""
    res1 = solve_subproblem_qaoa(sample_neighborhood, config={"seed": 20261005})
    res2 = solve_subproblem_qaoa(sample_neighborhood, config={"seed": 20261005})

    assert res1.objective == res2.objective
    assert res1.is_feasible == res2.is_feasible
    assert res1.metadata["total_shots"] == res2.metadata["total_shots"]
    assert res1.metadata["feasible_sample_rate"] == res2.metadata["feasible_sample_rate"]
    assert res1.metadata["raw_feasible_shots"] == res2.metadata["raw_feasible_shots"]


def test_subproblem_reintegration_rules(sample_problem, feasible_incumbent, sample_neighborhood):
    """Verify reintegration accepts strictly improving moves and rejects non-improving or infeasible."""
    # 1. Non-improving result
    res_non_improving = solve_subproblem_qaoa(sample_neighborhood)
    reint_non = reintegrate_neighborhood(
        sample_problem,
        feasible_incumbent,
        sample_neighborhood,
        res_non_improving,
    )
    assert reint_non.accepted is False
    assert reint_non.rejection_reason == "NON_IMPROVING_MOVE"
    assert reint_non.new_objective == reint_non.previous_objective

    # 2. Improving move (from classical enumeration) must be accepted
    res_enum = solve_subproblem_enumeration(sample_neighborhood)
    if res_enum.is_improving:
        reint_enum = reintegrate_neighborhood(
            sample_problem,
            feasible_incumbent,
            sample_neighborhood,
            res_enum,
        )
        assert reint_enum.accepted is True
        assert abs(reint_enum.actual_full_delta - res_enum.delta_vs_incumbent) < 1e-9
        assert reint_enum.new_objective < reint_enum.previous_objective


def test_classical_controls_agreement(sample_neighborhood):
    """Verify exact enumeration and CP-SAT match bit-for-bit on certified subproblem optimum."""
    res_enum = solve_subproblem_enumeration(sample_neighborhood)
    res_cpsat = solve_subproblem_cp_sat(sample_neighborhood)

    assert abs(res_enum.objective - res_cpsat.objective) < 1e-9
    assert res_enum.is_feasible is True
    assert res_cpsat.is_feasible is True
    assert res_enum.is_improving == res_cpsat.is_improving


def test_repair_mode_separation_and_classical_random_control(sample_neighborhood):
    """Verify repair mode is labeled separately and can be compared with random control."""
    # QAOA raw vs QAOA repaired
    res_raw = solve_subproblem_qaoa(sample_neighborhood, config={"enable_classical_repair": False})
    res_rep = solve_subproblem_qaoa(sample_neighborhood, config={"enable_classical_repair": True})

    assert res_raw.solver_id == "subproblem_qaoa_raw"
    assert res_rep.solver_id == "subproblem_qaoa_repaired"
    assert res_raw.metadata["enable_classical_repair"] is False
    assert res_rep.metadata["enable_classical_repair"] is True

    # Classical random control with identical repair operator
    rnd_rep = random_candidate(
        sample_neighborhood.subproblem,
        config={"shots": 1024, "seed": 20261005, "enable_classical_repair": True},
    )
    assert rnd_rep.metadata["enable_classical_repair"] is True
    assert "repaired_assignment" in rnd_rep.metadata or rnd_rep.solver_reported_objective is not None
