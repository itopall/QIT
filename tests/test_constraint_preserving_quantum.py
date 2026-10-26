"""Comprehensive unit and mathematical validation tests for TASK_OPT_16C.

Verifies:
1. Per-task XY ring mixer preserves Hamming weight ([H_M, W_t] = 0).
2. W4 state preparation creates exact uniform superposition in one-hot subspace.
3. 8-qubit compact binary encoding maps all 256 assignments bijectively.
4. Encoded objective values match classical enumeration for every basis state.
5. Capacity penalties evaluate identically across one-hot and compact binary.
6. Gate decomposition produces valid native gates with measurable depth.
"""

from __future__ import annotations

import itertools
import math
import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.circuit.library import XXPlusYYGate
from qiskit.quantum_info import Operator, SparsePauliOp, Statevector

from qit_solver.constraint_preserving_quantum import (
    CompactBinaryEncoding,
    apply_xy_ring_mixer,
    build_compact_binary_circuit,
    build_compact_binary_hamiltonian,
    build_one_hot_xy_circuit,
    encode_compact_binary,
    fast_walsh_hadamard_transform,
    prepare_w4_state,
    run_control_c_simulation,
    run_formulation_a_simulation,
    run_formulation_b_simulation,
)
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    DEFAULT_P_CAP,
    QuantumEncoding,
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)


@pytest.fixture
def sample_4task_problem() -> ResourceAllocationProblem:
    """Deterministic 4-task subproblem fixture with known capacities and costs."""
    tasks = ["T01", "T02", "T03", "T04"]
    resources = ["R1", "R2", "R3"]
    capacities = {"R1": 1, "R2": 1, "R3": 2}
    cost_matrix = {
        "T01": {"R1": 2.0, "R2": 5.0, "R3": 8.0, "DROP": 15.0},
        "T02": {"R1": 4.0, "R2": 1.0, "R3": 7.0, "DROP": 15.0},
        "T03": {"R1": 9.0, "R2": 3.0, "R3": 2.0, "DROP": 15.0},
        "T04": {"R1": 1.0, "R2": 6.0, "R3": 4.0, "DROP": 15.0},
    }
    return ResourceAllocationProblem(
        problem_id="sub_test_fixture_01",
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=resources,
        capacities=capacities,
        cost_matrix=cost_matrix,
        drop_enabled=True,
        drop_option="DROP",
    )


# ============================================================================
# Phase 1: Mathematical Validation Tests
# ============================================================================

def test_w4_state_preparation_subspace_integrity():
    """Verify W4 state preparation creates exact uniform one-hot superposition on 4 qubits."""
    qc = QuantumCircuit(4)
    prepare_w4_state(qc, [0, 1, 2, 3])

    sv = Statevector.from_instruction(qc)
    probs = sv.probabilities_dict()

    # Exact one-hot basis states in Qiskit bit order (|q3 q2 q1 q0>):
    expected_states = {"0001", "0010", "0100", "1000"}
    assert set(probs.keys()) == expected_states

    # Each state must have probability exactly 1/4 = 0.25
    for s in expected_states:
        assert math.isclose(probs[s], 0.25, abs_tol=1e-12)

    # Total one-hot probability must be 1.0
    assert math.isclose(sum(probs.values()), 1.0, abs_tol=1e-12)


def test_xy_ring_mixer_commutation_with_hamming_weight():
    """Verify mathematically that per-task XY ring mixer commutes with task Hamming weight operator."""
    # 4-qubit Hilbert space
    # Hamming weight operator: W = sum_{j=0}^3 (I - Z_j) / 2
    paulis_w = []
    for j in range(4):
        # Qiskit string: qubit 3 to qubit 0
        z_str = ["I"] * 4
        z_str[3 - j] = "Z"
        paulis_w.append(("".join(z_str), -0.5))
    ident_term = ("IIII", 2.0)
    paulis_w.append(ident_term)
    W_op = SparsePauliOp.from_list(paulis_w).simplify()
    W_mat = W_op.to_matrix()

    # XY ring mixer: H_M = 1/2 sum_{(j, k) in Ring} (X_j X_k + Y_j Y_k)
    ring_edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    paulis_hm = []
    for j, k in ring_edges:
        # XX term
        xx_str = ["I"] * 4
        xx_str[3 - j] = "X"
        xx_str[3 - k] = "X"
        paulis_hm.append(("".join(xx_str), 0.5))

        # YY term
        yy_str = ["I"] * 4
        yy_str[3 - j] = "Y"
        yy_str[3 - k] = "Y"
        paulis_hm.append(("".join(yy_str), 0.5))

    HM_op = SparsePauliOp.from_list(paulis_hm).simplify()
    HM_mat = HM_op.to_matrix()

    # Commutator [H_M, W] = H_M * W - W * H_M
    commutator = HM_mat @ W_mat - W_mat @ HM_mat
    max_abs_commutator = np.max(np.abs(commutator))

    assert max_abs_commutator < 1e-14, f"Commutator non-zero: {max_abs_commutator}"


def test_xy_ring_mixer_statevector_conservation_across_angles():
    """Verify that evolving under W4 + XY ring mixer leaves zero leakage outside one-hot subspace."""
    angles = [0.1, 0.4, 0.785, 1.2, 1.57, 2.5]
    for beta in angles:
        qc = QuantumCircuit(4)
        prepare_w4_state(qc, [0, 1, 2, 3])
        apply_xy_ring_mixer(qc, [0, 1, 2, 3], beta=beta)

        sv = Statevector.from_instruction(qc)
        probs = sv.probabilities_dict()

        for state_str, p in probs.items():
            wt = sum(int(b) for b in state_str)
            assert wt == 1, f"Found state {state_str} with Hamming weight {wt} != 1 at beta={beta}"

        assert math.isclose(sum(probs.values()), 1.0, abs_tol=1e-12)


def test_compact_binary_bijection(sample_4task_problem):
    """Verify 8-qubit compact binary encoding maps all 256 assignments bijectively."""
    enc = encode_compact_binary(sample_4task_problem)

    decoded_assignments = set()
    for int_val in range(256):
        assign = enc.decode_basis_int(int_val)
        # Verify complete and valid options
        assert set(assign.keys()) == set(sample_4task_problem.tasks)
        for t, opt in assign.items():
            assert opt in sample_4task_problem.get_eligible_options(t)

        # Round trip
        rec_int = enc.encode_assignment(assign)
        assert rec_int == int_val

        # Bitstring round trip
        bitstr = "".join(str((int_val >> q) & 1) for q in reversed(range(8)))
        assign_from_str = enc.decode_bitstring(bitstr)
        assert assign_from_str == assign

        # Uniqueness
        tup = tuple(assign[t] for t in sample_4task_problem.tasks)
        decoded_assignments.add(tup)

    assert len(decoded_assignments) == 256


def test_objective_integrity_against_classical_enumeration(sample_4task_problem):
    """Verify that encoded objective values match classical enumeration for every basis assignment."""
    prob = sample_4task_problem
    enc_one_hot = encode_problem(prob)
    enc_binary = encode_compact_binary(prob)

    # Build Pauli Z Hamiltonian for compact binary
    H_binary = build_compact_binary_hamiltonian(prob, enc_binary)

    # Exhaustive check across all 256 configurations
    options = ["DROP", "R1", "R2", "R3"]
    for combo in itertools.product(options, repeat=4):
        assign = {prob.tasks[i]: combo[i] for i in range(4)}

        # 1. Classical exact cost and capacity penalty
        cost = sum(prob.get_cost(t, assign[t]) for t in prob.tasks)
        cap_penalty = 0.0
        for r in prob.resources:
            u = sum(1 for opt in combo if opt == r)
            k = prob.capacities[r] + 1
            if u >= k:
                cap_penalty += math.comb(u, k)
        expected_energy = cost + DEFAULT_P_CAP * cap_penalty

        # 2. Formulation A (16-bit one-hot) energy evaluation
        bits16 = [0] * 16
        for q, (t, opt) in enumerate(enc_one_hot.var_map):
            if assign[t] == opt:
                bits16[q] = 1
        b16_str = "".join(str(b) for b in reversed(bits16))
        energy_a = evaluate_bitstring_energy(b16_str, prob, enc_one_hot)

        # 3. Formulation B (8-bit compact binary) energy evaluation
        int_val = enc_binary.encode_assignment(assign)
        energy_b = enc_binary.evaluate_energy(int_val, prob)

        # 4. Formulation B Pauli Z Hamiltonian eigenvalue
        bits8 = [(int_val >> q) & 1 for q in range(8)]
        # Evaluate diagonal SparsePauliOp directly
        h_eval = 0.0
        for p_str, coeff in zip(H_binary.paulis.to_labels(), H_binary.coeffs):
            term = coeff.real
            for q, char in enumerate(reversed(p_str)):
                if char == "Z" and bits8[q] == 1:
                    term = -term
            h_eval += term

        # Assert all match bit-for-bit
        assert math.isclose(energy_a, expected_energy, abs_tol=1e-9)
        assert math.isclose(energy_b, expected_energy, abs_tol=1e-9)
        assert math.isclose(h_eval, expected_energy, abs_tol=1e-9)


def test_circuit_gate_decompositions(sample_4task_problem):
    """Verify native gate decompositions and depth measurement for both formulations."""
    prob = sample_4task_problem
    enc_a = encode_problem(prob)
    enc_b = encode_compact_binary(prob)

    # Formulation A: 16 qubits
    qc_a = build_one_hot_xy_circuit(prob, enc_a, gamma=0.3, beta=0.5)
    qc_a_dec = qc_a.decompose()
    ops_a = qc_a_dec.count_ops()
    assert qc_a.num_qubits == 16
    assert qc_a_dec.depth() > 0
    assert ops_a.get("cx", 0) >= 32  # Ring mixer has 32 CX

    # Formulation B: 8 qubits
    qc_b = build_compact_binary_circuit(prob, enc_b, gamma=0.3, beta=0.5)
    qc_b_dec = qc_b.decompose()
    ops_b = qc_b_dec.count_ops()
    assert qc_b.num_qubits == 8
    assert qc_b_dec.depth() > 0


def test_simulation_execution_sanity(sample_4task_problem):
    """Test that all three adapters run and produce valid shot distributions."""
    prob = sample_4task_problem
    incumbent_cost = 25.0
    certified_opt = 10.0

    # Formulation A
    res_a = run_formulation_a_simulation(
        prob, incumbent_cost, certified_opt,
        gamma_grid=(0.2,), beta_grid=(0.4,),
        total_shot_budget=64, seed=20261005,
    )
    assert res_a.total_shots == 64
    assert res_a.structural_validity_rate == 1.0  # 100% one-hot valid
    assert 0.0 <= res_a.feasibility_rate <= 1.0

    # Formulation B
    res_b = run_formulation_b_simulation(
        prob, incumbent_cost, certified_opt,
        gamma_grid=(0.2,), beta_grid=(0.4,),
        total_shot_budget=64, seed=20261005,
    )
    assert res_b.total_shots == 64
    assert res_b.structural_validity_rate == 1.0  # 100% valid by bijection
    assert 0.0 <= res_b.feasibility_rate <= 1.0

    # Control C
    res_c = run_control_c_simulation(
        prob, incumbent_cost, certified_opt,
        total_shots=64, seed=20261005,
    )
    assert res_c.total_shots == 64
    assert res_c.structural_validity_rate == 1.0
    assert 0.0 <= res_c.feasibility_rate <= 1.0
