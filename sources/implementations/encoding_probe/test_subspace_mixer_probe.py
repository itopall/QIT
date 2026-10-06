"""Comprehensive test suite for One-Hot Subspace Mixer probe."""

from __future__ import annotations

import unittest
import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Operator, Statevector
from qiskit_aer import AerSimulator

from fixture import (
    CAPACITIES,
    COST_MATRIX,
    OPTIONS,
    P_CAP,
    P_STRUCT,
    RESOURCES,
    evaluate_assignment,
    get_fixture_metadata,
)
from one_hot import build_one_hot_hamiltonian, decode_one_hot_bitstring
from one_hot_subspace import (
    build_block_ring_mixer,
    build_one_hot_subspace_circuit,
    build_w4_ladder_circuit,
    verify_subspace_invariance_exhaustive,
)
from transpilation import load_frozen_target, run_transpilation_comparison


class TestOneHotSubspaceMixer(unittest.TestCase):
    def test_fixture_integrity(self):
        meta = get_fixture_metadata()
        self.assertEqual(meta["fixture_digest"], "c9a15037be5a0edece62201f17877baf22019c5906683f33f061f15d82e18255")

    def test_w4_state_prep(self):
        qc = QuantumCircuit(4)
        qc.compose(build_w4_ladder_circuit([0, 1, 2, 3]), inplace=True)
        sv = Statevector.from_instruction(qc)
        probs = sv.probabilities()

        valid_indices = {1, 2, 4, 8}
        for idx in range(16):
            if idx in valid_indices:
                self.assertAlmostEqual(probs[idx], 0.25, places=10)
                self.assertAlmostEqual(abs(sv.data[idx]), 0.5, places=10)
            else:
                self.assertAlmostEqual(probs[idx], 0.0, places=10)
                self.assertAlmostEqual(abs(sv.data[idx]), 0.0, places=10)

    def test_ring_mixer_subspace_invariance(self):
        for beta in [0.1, 0.5, 0.785, 1.57]:
            mixer_qc = build_block_ring_mixer(beta=beta, task_qubits=[0, 1, 2, 3])
            op = Operator(mixer_qc).data
            valid_indices = [1, 2, 4, 8]
            invalid_indices = [i for i in range(16) if i not in valid_indices]

            leakage_out = op[np.ix_(invalid_indices, valid_indices)]
            self.assertAlmostEqual(float(np.max(np.abs(leakage_out))), 0.0, places=10)

            sub_u = op[np.ix_(valid_indices, valid_indices)]
            u_err = float(np.max(np.abs(sub_u.conj().T @ sub_u - np.eye(4))))
            self.assertLess(u_err, 1e-12)

    def test_block_number_operator_commutativity(self):
        # N = sum_{q=0}^3 (I - Z_q)/2
        Z = np.array([[1, 0], [0, -1]], dtype=complex)
        I = np.eye(2, dtype=complex)
        N_single = 0.5 * (I - Z)

        N_tot = np.zeros((16, 16), dtype=complex)
        for q in range(4):
            ops = [I] * 4
            ops[3 - q] = N_single  # Qiskit qubit 0 is rightmost in tensor product
            t = ops[0]
            for op in ops[1:]:
                t = np.kron(t, op)
            N_tot += t

        for beta in [0.3, 0.7]:
            mixer_qc = build_block_ring_mixer(beta=beta, task_qubits=[0, 1, 2, 3])
            U_M = Operator(mixer_qc).data
            comm = U_M @ N_tot - N_tot @ U_M
            self.assertLess(float(np.max(np.abs(comm))), 1e-12)

    def test_full_12q_circuit_zero_leakage(self):
        qc = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=10.0, p_struct=0.0, include_measurement=False)
        sv = Statevector.from_instruction(qc)
        probs = sv.probabilities_dict()

        invalid_prob = sum(p for b, p in probs.items() if decode_one_hot_bitstring(b) is None)
        valid_prob = sum(p for b, p in probs.items() if decode_one_hot_bitstring(b) is not None)

        self.assertAlmostEqual(invalid_prob, 0.0, places=10)
        self.assertAlmostEqual(valid_prob, 1.0, places=10)

    def test_p_struct_invariance_on_subspace(self):
        # Verifies that p_struct=15.0 and p_struct=0.0 yield identical statevectors
        qc_0 = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=10.0, p_struct=0.0, include_measurement=False)
        qc_15 = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=10.0, p_struct=15.0, include_measurement=False)

        sv_0 = Statevector.from_instruction(qc_0)
        sv_15 = Statevector.from_instruction(qc_15)

        overlap = abs(np.vdot(sv_0.data, sv_15.data))
        self.assertAlmostEqual(overlap, 1.0, places=6)

    def test_aer_shots_zero_structural_leakage(self):
        sim = AerSimulator()
        qc = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=10.0, p_struct=0.0, include_measurement=True).decompose()
        res = sim.run(qc, shots=1024, seed_simulator=20261001).result()
        counts = res.get_counts()

        for b in counts.keys():
            self.assertIsNotNone(decode_one_hot_bitstring(b), f"Found structurally invalid bitstring: {b}")

    def test_transpilation_on_frozen_target(self):
        target, digest = load_frozen_target()
        self.assertEqual(digest, "dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0")

        qc = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=10.0, p_struct=0.0, include_measurement=True)
        res = run_transpilation_comparison(qc, target=target, seed=20261005, opt_level=1)

        self.assertEqual(res["physical_qubit_count"], 12)
        self.assertLess(res["routed_cz_count"], 200)
        self.assertLess(res["routed_depth"], 300)


if __name__ == "__main__":
    unittest.main()
