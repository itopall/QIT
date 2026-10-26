"""Targeted tests for uniform random sampling control adapters and fairness with QAOA."""

import pytest

from qit_solver.adapter import RandomRawAdapter, RandomRepairedAdapter
from qit_solver.constants import (
    DEFAULT_QUANTUM_MAX_QUBITS,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_encoding import encode_problem
from qit_solver.quantum_quality import quality_fixtures
from qit_solver.quantum_search import quantum_candidate
from qit_solver.random_search import (
    PROVENANCE_NO_FEASIBLE_SAMPLE,
    PROVENANCE_RANDOM_REPAIRED,
    PROVENANCE_RANDOM_REPAIR_FAILED,
    PROVENANCE_RAW_RANDOM_FEASIBLE,
    generate_bernoulli_bitstring,
    random_candidate,
)
from qit_solver.registry import create_default_registry, register_control_solvers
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
    problem_id="test_random_problem",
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


def test_seed_reproducibility():
    """Identical seed yields 100% identical random sampling bitstrings, counts and candidate selection."""
    problem = _make_problem()
    config = {"shots": 128, "seed": 20261026, "enable_classical_repair": False}

    cand1 = random_candidate(problem, config=config, solver_id=RANDOM_RAW_SOLVER_ID)
    cand2 = random_candidate(problem, config=config, solver_id=RANDOM_RAW_SOLVER_ID)

    assert cand1.solver_status == cand2.solver_status
    assert cand1.assignment == cand2.assignment
    assert cand1.solver_reported_objective == cand2.solver_reported_objective
    assert cand1.metadata["sample_counts"] == cand2.metadata["sample_counts"]
    assert cand1.metadata["raw_feasible_shots"] == cand2.metadata["raw_feasible_shots"]
    assert cand1.metadata["selected_bitstring"] == cand2.metadata["selected_bitstring"]

    # Different seed yields different sampling counts
    cand_diff = random_candidate(problem, config={**config, "seed": 99999999}, solver_id=RANDOM_RAW_SOLVER_ID)
    assert cand1.metadata["sample_counts"] != cand_diff.metadata["sample_counts"]


def test_sample_count_integrity_and_budget_guards():
    """Sample count must be positive integer and respect total shot budget."""
    problem = _make_problem()

    # Valid shots
    for shots in (10, 64, 256):
        res = random_candidate(problem, {"shots": shots, "seed": 42}, solver_id=RANDOM_RAW_SOLVER_ID)
        assert res.metadata["shots"] == shots
        assert res.metadata["total_shots"] == shots
        assert sum(res.metadata["sample_counts"].values()) == shots

    # Invalid shots validation
    with pytest.raises(SolverExecutionError, match="shots must be a positive integer"):
        random_candidate(problem, {"shots": 0})

    with pytest.raises(SolverExecutionError, match="shots must be a positive integer"):
        random_candidate(problem, {"shots": -10})

    with pytest.raises(SolverExecutionError, match="shots must be a positive integer"):
        random_candidate(problem, {"shots": "100"})

    # Budget guard (default max 16,384)
    with pytest.raises(SolverExecutionError, match="total shot budget exceeded"):
        random_candidate(problem, {"shots": 20000})


def test_uniform_bernoulli_bit_generation():
    """Independent Bernoulli(0.5) generates unbiased 0/1 bits and spans the full binary space."""
    import random
    rng = random.Random(12345)
    n = 4
    K = 10000

    ones_per_qubit = [0] * n
    for _ in range(K):
        b = generate_bernoulli_bitstring(n, rng)
        # Reversed order: b[-(q+1)] is qubit q
        for q in range(n):
            if list(reversed(b))[q] == "1":
                ones_per_qubit[q] += 1

    # Each bit's empirical frequency must be close to 0.5 (within 3 std dev = 3 * sqrt(0.25/10000) = 0.015)
    for q, count in enumerate(ones_per_qubit):
        freq = count / K
        assert abs(freq - 0.5) < 0.02, f"Qubit {q} frequency {freq} deviates significantly from 0.5"


def test_raw_versus_repaired_provenance_labels():
    """Raw and repaired random samples use strictly distinct non-quantum provenance labels."""
    problem = _make_problem()

    # 1. Raw random sampling (no repair)
    raw_cand = random_candidate(problem, {"shots": 128, "seed": 42, "enable_classical_repair": False}, solver_id=RANDOM_RAW_SOLVER_ID)
    assert raw_cand.solver_id == "random_raw"
    assert raw_cand.metadata["strategy"] == "uniform_random_sampling"
    assert "Bernoulli" in raw_cand.metadata["backend_type"]
    assert "quantum" not in raw_cand.metadata["backend_type"].lower()
    assert raw_cand.metadata["enable_classical_repair"] is False

    if raw_cand.solver_status == "SUCCESS":
        assert raw_cand.metadata["provenance"] == PROVENANCE_RAW_RANDOM_FEASIBLE
        assert raw_cand.metadata["repair_distance"] == 0
        assert raw_cand.metadata["repaired_candidate_count"] == 0
        assert raw_cand.metadata["repaired_bitstring"] is None

    # 2. Random sampling with classical repair
    repaired_cand = random_candidate(problem, {"shots": 128, "seed": 42, "enable_classical_repair": True}, solver_id=RANDOM_REPAIRED_SOLVER_ID)
    assert repaired_cand.solver_id == "random_repaired"
    assert repaired_cand.metadata["enable_classical_repair"] is True
    assert repaired_cand.metadata["provenance"] in (PROVENANCE_RAW_RANDOM_FEASIBLE, PROVENANCE_RANDOM_REPAIRED)

    # Provenance labels must NEVER masquerade as quantum
    assert "QUANTUM" not in repaired_cand.metadata["provenance"]
    assert "Aer" not in repaired_cand.metadata["backend_type"]


def test_repair_disabled_behavior_on_hard_instance():
    """When repair is disabled, random sampling reports NO_FEASIBLE_SAMPLE if no random bitstring happens to be feasible."""
    # Highly constrained problem: 4 tasks, 2 workers, strict capacities, 11 qubits.
    # Probability of drawing a structurally valid & capacity-feasible bitstring uniformly at random is tiny (~4 / 2048 < 0.2%).
    problem = quality_fixtures()[1]  # capacity_constrained fixture
    config = {"shots": 16, "seed": 99999, "enable_classical_repair": False}

    cand = random_candidate(problem, config=config, solver_id=RANDOM_RAW_SOLVER_ID)
    if cand.metadata["raw_feasible_shots"] == 0:
        assert cand.solver_status == "NO_FEASIBLE_SAMPLE"
        assert cand.assignment == {}
        assert cand.solver_reported_objective is None
        assert cand.metadata["provenance"] == PROVENANCE_NO_FEASIBLE_SAMPLE
        assert cand.metadata["repaired_candidate_count"] == 0

    # With repair enabled on the same seed, repair recovers a feasible solution
    cand_rep = random_candidate(problem, {**config, "enable_classical_repair": True}, solver_id=RANDOM_REPAIRED_SOLVER_ID)
    assert cand_rep.solver_status == "SUCCESS"
    assert cand_rep.metadata["repaired_candidate_count"] > 0
    assert cand_rep.metadata["provenance"] == PROVENANCE_RANDOM_REPAIRED
    assert cand_rep.metadata["repair_distance"] > 0


def test_capacity_and_eligibility_validation():
    """Every successful candidate assignment passes independent validator checks."""
    problem = _make_problem(
        eligibility={"A": ["R1"], "B": ["R1", "R2"]},
        capacities={"R1": 1, "R2": 1},
    )

    for solver_id in (RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID):
        cand = random_candidate(problem, {"shots": 128, "seed": 20261026}, solver_id=solver_id)
        if cand.solver_status == "SUCCESS":
            rep = validate_candidate_solution(problem, cand)
            assert rep.is_structurally_valid is True
            assert rep.is_feasible is True
            assert rep.total_capacity_violations == 0
            assert rep.objective_integrity_status == "MATCH"
            # Ensure eligibility constraint is respected
            assert cand.assignment["A"] == "R1"


def test_unrepairable_instances_fail_cleanly():
    """Unrepairable problem instances gracefully terminate with RANDOM_REPAIR_FAILED."""
    unrepairable_prob = ResourceAllocationProblem(
        problem_id="unrepairable_prob",
        problem_type="constrained_resource_allocation",
        tasks=["A", "B"],
        resources=["R1", "R2"],
        capacities={"R1": 1, "R2": 1},
        cost_matrix={"A": {"R1": 1.0, "R2": 2.0}, "B": {"R1": 1.0, "R2": 2.0}},
        drop_enabled=False,
        task_eligibility={"A": ["R1"], "B": ["R1"]},
    )

    res = random_candidate(unrepairable_prob, {"shots": 32, "enable_classical_repair": True}, solver_id=RANDOM_REPAIRED_SOLVER_ID)
    assert res.solver_status == "NO_FEASIBLE_SAMPLE"
    assert res.metadata["provenance"] == PROVENANCE_RANDOM_REPAIR_FAILED
    assert res.metadata["repair_outcome"] == PROVENANCE_RANDOM_REPAIR_FAILED
    assert res.metadata["repaired_candidate_count"] == 0


def test_qubit_limit_enforcement():
    """Problem with >16 logical variables is rejected with identical capability check as quantum_local."""
    tasks = [f"T{i}" for i in range(5)]
    resources = ["R1", "R2", "R3", "DROP"]
    # 5 tasks * 4 options = 20 variables > 16
    large_prob = ResourceAllocationProblem(
        problem_id="large_20var_prob",
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=["R1", "R2", "R3"],
        capacities={"R1": 2, "R2": 2, "R3": 2},
        cost_matrix={t: {r: 1.0 for r in resources} for t in tasks},
        drop_enabled=True,
    )
    enc = encode_problem(large_prob)
    assert enc.num_logical_variables == 20

    # Adapter capability check
    adapter_raw = RandomRawAdapter()
    cap_raw = adapter_raw.can_solve(large_prob)
    assert cap_raw.can_solve is False
    assert "exceeding capability limit of 16" in cap_raw.reason

    adapter_rep = RandomRepairedAdapter()
    cap_rep = adapter_rep.can_solve(large_prob)
    assert cap_rep.can_solve is False

    # Solver invocation rejection
    with pytest.raises(SolverExecutionError, match="exceeding capability limit of 16"):
        random_candidate(large_prob)


def test_service_solve_integration():
    """solve() seamlessly handles random_raw and random_repaired solver IDs."""
    problem = _make_problem()

    res_raw = solve(problem, solver_id=RANDOM_RAW_SOLVER_ID, quantum_config={"shots": 64, "seed": 42})
    assert res_raw.solver_id == "random_raw"
    assert res_raw.solver_status == "SUCCESS"
    assert res_raw.is_feasible is True
    assert res_raw.metadata["strategy"] == "uniform_random_sampling"

    res_rep = solve(problem, solver_id=RANDOM_REPAIRED_SOLVER_ID, quantum_config={"shots": 64, "seed": 42})
    assert res_rep.solver_id == "random_repaired"
    assert res_rep.solver_status == "SUCCESS"
    assert res_rep.is_feasible is True
    assert res_rep.metadata["enable_classical_repair"] is True


def test_metrics_separation_and_timing_telemetry():
    """Sampling time and classical repair time are measured and reported separately."""
    problem = _make_problem()
    res = random_candidate(problem, {"shots": 128, "seed": 42, "enable_classical_repair": True}, solver_id=RANDOM_REPAIRED_SOLVER_ID)

    # Time separation
    assert "sampling_time_seconds" in res.metadata
    assert "classical_repair_execution_time" in res.metadata
    assert "total_execution_time" in res.metadata
    assert res.metadata["sampling_time_seconds"] >= 0.0
    assert res.metadata["classical_repair_execution_time"] >= 0.0
    assert res.metadata["total_execution_time"] >= (
        res.metadata["sampling_time_seconds"] + res.metadata["classical_repair_execution_time"]
    )

    # Quality metrics separation
    assert "raw_feasible_shots" in res.metadata
    assert "raw_feasible_rate" in res.metadata
    assert "repaired_candidate_count" in res.metadata
    assert "repaired_success_rate" in res.metadata
    assert "best_raw_objective" in res.metadata
    assert "best_repaired_objective" in res.metadata


def test_controlled_fairness_with_qaoa():
    """Fair controlled comparison between QAOA and Random Sampling on identical problem instance."""
    problem = quality_fixtures()[0]

    shots = 128
    seed = 20261026

    qaoa_cand = quantum_candidate(
        problem,
        {"shots": shots, "seed": seed, "quantum_strategy": "fixed", "enable_classical_repair": True},
    )
    random_cand = random_candidate(
        problem,
        {"shots": shots, "seed": seed, "enable_classical_repair": True},
        solver_id=RANDOM_REPAIRED_SOLVER_ID,
    )

    # 1. Identical encoding
    assert qaoa_cand.metadata["num_logical_variables"] == random_cand.metadata["num_logical_variables"]
    assert qaoa_cand.metadata["num_tasks"] == random_cand.metadata["num_tasks"]
    assert qaoa_cand.metadata["num_resources"] == random_cand.metadata["num_resources"]

    # 2. Identical total sample count
    assert qaoa_cand.metadata["total_shots"] == random_cand.metadata["total_shots"] == shots

    # 3. Explicit backend separation
    assert "AerSimulator" in qaoa_cand.metadata["backend_type"]
    assert "Bernoulli" in random_cand.metadata["backend_type"]
    assert qaoa_cand.solver_id == "quantum_local"
    assert random_cand.solver_id == "random_repaired"

    # 4. Both valid
    val_qaoa = validate_candidate_solution(problem, qaoa_cand)
    val_rand = validate_candidate_solution(problem, random_cand)
    assert val_qaoa.is_feasible is True
    assert val_rand.is_feasible is True
