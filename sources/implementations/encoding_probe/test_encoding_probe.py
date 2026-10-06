"""Comprehensive test suite for the Resource Allocation encoding probe."""

from __future__ import annotations

import unittest
from pathlib import Path

from compact_binary import (
    analyze_compact_binary_hamiltonian,
    build_compact_binary_circuit,
    build_compact_binary_hamiltonian,
    decode_compact_binary_bitstring,
)
from fixture import (
    CAPACITIES,
    COST_MATRIX,
    OPTIONS,
    P_CAP,
    P_STRUCT,
    RESOURCES,
    enumerate_all_assignments,
    evaluate_assignment,
    get_fixture_metadata,
)
from one_hot import (
    analyze_one_hot_hamiltonian,
    build_one_hot_circuit,
    build_one_hot_hamiltonian,
    decode_one_hot_bitstring,
)
from simulation import (
    evaluate_statevector_metrics,
    verify_classical_quantum_exact_agreement,
)
from transpilation import (
    EXPECTED_TARGET_SNAPSHOT_DIGEST,
    load_frozen_target,
    run_transpilation_comparison,
)


class TestFixture(unittest.TestCase):
    def test_fixture_classical_enumeration(self):
        meta = get_fixture_metadata()
        self.assertEqual(meta["total_assignments"], 64)
        self.assertEqual(meta["feasible_count"], 34)
        self.assertEqual(meta["infeasible_count"], 30)
        self.assertAlmostEqual(meta["feasible_fraction"], 34 / 64, places=6)
        self.assertEqual(meta["optimum_assignment"], ["R1", "R2", "R3"])
        self.assertEqual(meta["optimum_cost"], 8)

    def test_capacity_competition(self):
        # T0 and T1 both prefer R1
        self.assertEqual(COST_MATRIX[0]["R1"], 2)
        self.assertEqual(COST_MATRIX[1]["R1"], 3)
        # Infeasible collision ('R1', 'R1', 'R3') has raw cost 7
        infeas_eval = evaluate_assignment(("R1", "R1", "R3"))
        self.assertFalse(infeas_eval.is_feasible)
        self.assertEqual(infeas_eval.raw_cost, 7)
        self.assertEqual(infeas_eval.capacity_violations, 1)
        self.assertEqual(infeas_eval.penalized_cost, 7.0 + P_CAP * 1.0)
        # Optimal feasible has raw cost 8
        feas_eval = evaluate_assignment(("R1", "R2", "R3"))
        self.assertTrue(feas_eval.is_feasible)
        self.assertEqual(feas_eval.raw_cost, 8)
        self.assertEqual(feas_eval.capacity_violations, 0)
        self.assertEqual(feas_eval.penalized_cost, 8.0)


class TestCompactBinary(unittest.TestCase):
    def test_all_64_bitstrings_valid(self):
        seen_assignments = set()
        for idx in range(64):
            bitstr = f"{idx:06b}"
            assignment = decode_compact_binary_bitstring(bitstr)
            self.assertEqual(len(assignment), 3)
            for opt in assignment:
                self.assertIn(opt, OPTIONS)
            seen_assignments.add(assignment)
        self.assertEqual(len(seen_assignments), 64)

    def test_hamiltonian_properties(self):
        H_total, H_cost, H_cap = build_compact_binary_hamiltonian()
        analysis = analyze_compact_binary_hamiltonian(H_total)
        self.assertEqual(analysis["num_qubits"], 6)
        self.assertEqual(analysis["max_pauli_weight"], 4)
        # Weights should include 4, 3, 2, 1, 0
        dist = analysis["weight_distribution"]
        self.assertIn(4, dist)
        self.assertIn(3, dist)
        self.assertEqual(dist[4], 3)
        self.assertEqual(dist[3], 12)


class TestOneHot(unittest.TestCase):
    def test_decoding_space(self):
        valid_count = 0
        invalid_count = 0
        valid_assignments = set()
        for idx in range(4096):
            bitstr = f"{idx:012b}"
            assignment = decode_one_hot_bitstring(bitstr)
            if assignment is None:
                invalid_count += 1
            else:
                valid_count += 1
                valid_assignments.add(assignment)
        self.assertEqual(valid_count, 64)
        self.assertEqual(invalid_count, 4032)
        self.assertEqual(len(valid_assignments), 64)

    def test_hamiltonian_properties(self):
        H_total, H_cost, H_struct, H_cap = build_one_hot_hamiltonian()
        analysis = analyze_one_hot_hamiltonian(H_total)
        self.assertEqual(analysis["num_qubits"], 12)
        self.assertEqual(analysis["max_pauli_weight"], 2)
        dist = analysis["weight_distribution"]
        self.assertNotIn(3, dist)
        self.assertNotIn(4, dist)
        self.assertEqual(dist[2], 27)


class TestCorrectnessAgreement(unittest.TestCase):
    def test_exact_agreement_on_64_states(self):
        res = verify_classical_quantum_exact_agreement()
        self.assertTrue(res["passed"])
        self.assertEqual(res["checked_valid_assignments"], 64)
        self.assertEqual(res["cb_mismatches"], 0)
        self.assertEqual(res["oh_mismatches"], 0)
        self.assertEqual(res["cross_mismatches"], 0)
        self.assertEqual(res["invalid_oh_violations"], 0)


class TestTranspilation(unittest.TestCase):
    def test_load_target_and_transpile(self):
        target, digest = load_frozen_target()
        self.assertEqual(digest, EXPECTED_TARGET_SNAPSHOT_DIGEST)
        self.assertEqual(target.num_qubits, 156)

        # Transpile CB
        qc_cb = build_compact_binary_circuit(gamma=0.5, beta=0.5, include_measurement=True)
        cb_res = run_transpilation_comparison(qc_cb, target=target, seed=20261005, opt_level=1)
        self.assertEqual(cb_res["physical_qubit_count"], 6)
        self.assertEqual(cb_res["unrouted_cz_count"], 96)
        self.assertEqual(cb_res["routed_cz_count"], 174)
        self.assertEqual(cb_res["cz_routing_overhead"], 78)

        # Transpile OH
        qc_oh = build_one_hot_circuit(gamma=0.5, beta=0.5, include_measurement=True)
        oh_res = run_transpilation_comparison(qc_oh, target=target, seed=20261005, opt_level=1)
        self.assertEqual(oh_res["physical_qubit_count"], 12)
        self.assertEqual(oh_res["unrouted_cz_count"], 54)
        self.assertEqual(oh_res["routed_cz_count"], 135)
        self.assertEqual(oh_res["cz_routing_overhead"], 81)


if __name__ == "__main__":
    unittest.main()
