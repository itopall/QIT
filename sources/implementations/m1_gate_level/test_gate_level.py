"""Contract tests for the accepted two-qubit M1 gate-level realization."""

from __future__ import annotations

import math
import unittest

import numpy as np
from qiskit.quantum_info import Operator, Statevector

from abstract_reference import (
    H_C, H_M, INITIAL, P_F, full_state, mixer_closed_form,
    mixer_matrix, phase_diagonal, phase_matrix,
)
from candidate_validation import decode_and_validate
from gate_circuits import (
    counts_key_to_canonical, full_circuit, mixer_circuit,
    phase_circuit, preparation_circuit, statevector_index_to_canonical,
)
from validation_metrics import (
    leakage, operator_distance_upper_bound, state_distance, total_variation,
)


BETA_GRID = [0, math.pi / (4 * math.sqrt(2)), math.pi / (2 * math.sqrt(2)),
             math.pi / math.sqrt(2), 3 * math.pi / (2 * math.sqrt(2))]
GAMMA_GRID = [0, math.pi / 4, math.pi / 2, math.pi, 3 * math.pi / 2]
EXTRA_PAIRS = [
    (2 * math.pi * ((7 * k) % 23) / 23,
     (2 * math.pi / math.sqrt(2)) * ((11 * k) % 29) / 29)
    for k in range(1, 21)
]


class AcceptedContractTests(unittest.TestCase):
    def test_abstract_reference_self_check(self):
        self.assertTrue(np.array_equal(H_M, H_M.conj().T))
        self.assertTrue(np.array_equal(H_M @ H_M @ H_M, 2 * H_M))
        self.assertTrue(np.array_equal(H_M @ P_F - P_F @ H_M, np.zeros((4, 4))))
        for beta in BETA_GRID + [p[1] for p in EXTRA_PAIRS] + [2 * math.pi / math.sqrt(2)]:
            self.assertLess(np.linalg.norm(mixer_matrix(beta) - mixer_closed_form(beta), 2), 1e-12)
        for gamma in GAMMA_GRID + [p[0] for p in EXTRA_PAIRS] + [2 * math.pi]:
            self.assertLess(np.linalg.norm(phase_matrix(gamma) - phase_diagonal(gamma), 2), 1e-12)

    def test_preparation_deterministic_and_feasible(self):
        circuit = preparation_circuit()
        self.assertEqual(circuit.num_qubits, 2)
        self.assertEqual(circuit.num_clbits, 0)
        self.assertFalse(any(item.operation.name in {'measure', 'reset'} for item in circuit.data))
        state = Statevector.from_instruction(circuit).data
        self.assertLess(state_distance(state, INITIAL), 1e-7)
        self.assertLess(leakage(state), 1e-8)

    def test_mixer_full_operator_and_relative_phase_inputs(self):
        vectors = [np.eye(4, dtype=complex)[:, i] for i in range(4)]
        vectors += [np.array([1, 1, 0, 0], complex) / math.sqrt(2),
                    np.array([0, 1, 1j, 0], complex) / math.sqrt(2)]
        for beta in BETA_GRID + [p[1] for p in EXTRA_PAIRS]:
            with self.subTest(beta=beta):
                gate = Operator(mixer_circuit(beta)).data
                ref = mixer_matrix(beta)
                self.assertLess(operator_distance_upper_bound(gate, ref), 1e-7)
                for vector in vectors:
                    self.assertLess(state_distance(gate @ vector, ref @ vector), 1e-7)
                    if abs(vector[3]) < 1e-14:
                        self.assertLess(leakage(gate @ vector), 1e-8)
                self.assertLess(state_distance(gate[:, 3], np.eye(4)[:, 3]), 1e-7)

    def test_phase_full_operator_and_invalid_extension(self):
        for gamma in GAMMA_GRID + [p[0] for p in EXTRA_PAIRS]:
            with self.subTest(gamma=gamma):
                gate = Operator(phase_circuit(gamma)).data
                self.assertLess(operator_distance_upper_bound(gate, phase_matrix(gamma)), 1e-7)
                self.assertLess(abs(gate[3, 3] - 1), 1e-7)

    def test_full_grid_and_deterministic_pairs(self):
        pairs = [(g, b) for g in GAMMA_GRID for b in BETA_GRID] + EXTRA_PAIRS
        self.assertEqual(len(pairs), 45)
        for gamma, beta in pairs:
            with self.subTest(gamma=gamma, beta=beta):
                gate = Statevector.from_instruction(full_circuit(gamma, beta)).data
                ref = full_state(gamma, beta)
                self.assertLess(state_distance(gate, ref), 1e-6)
                self.assertLess(total_variation(gate, ref), 1e-6)
                self.assertLess(leakage(gate), 1e-8)

    def test_boundaries_and_periodicity(self):
        beta_period = 2 * math.pi / math.sqrt(2)
        self.assertLess(operator_distance_upper_bound(
            Operator(mixer_circuit(beta_period)).data, np.eye(4)), 1e-7)
        self.assertLess(operator_distance_upper_bound(
            Operator(phase_circuit(2 * math.pi)).data, np.eye(4)), 1e-7)
        self.assertLess(operator_distance_upper_bound(
            Operator(mixer_circuit(.37 + beta_period)).data,
            Operator(mixer_circuit(.37)).data), 1e-7)

    def test_bit_order_and_independent_validation(self):
        self.assertEqual([statevector_index_to_canonical(i) for i in range(4)],
                         ['00', '01', '10', '11'])
        self.assertEqual([counts_key_to_canonical(s) for s in ('00', '01', '10', '11')],
                         ['00', '01', '10', '11'])
        self.assertTrue(decode_and_validate('01').accept_improvement)
        invalid = decode_and_validate('11')
        self.assertFalse(invalid.hard_feasible)
        self.assertFalse(invalid.accept_improvement)
        self.assertEqual(invalid.objective_diagnostic, -1)
        for bad in ('1', '111', '2a'):
            with self.assertRaises(ValueError):
                counts_key_to_canonical(bad)
        with self.assertRaises(ValueError):
            counts_key_to_canonical('01', register_order='c0c1')

    def test_measurement_wiring_and_primitive_gate_set(self):
        measured = full_circuit(math.pi / 4, math.pi / (2 * math.sqrt(2)), measure=True)
        measurements = [item for item in measured.data if item.operation.name == 'measure']
        self.assertEqual(len(measurements), 2)
        self.assertEqual([(measured.find_bit(item.qubits[0]).index,
                           measured.find_bit(item.clbits[0]).index) for item in measurements],
                         [(0, 0), (1, 1)])
        for circuit in (preparation_circuit(), phase_circuit(.3), mixer_circuit(.4), measured):
            self.assertTrue({item.operation.name for item in circuit.data}.issubset(
                {'ry', 'x', 'cx', 'p', 'h', 'rz', 'measure'}))

    def test_negative_fixtures_are_detected(self):
        # A feasible input deliberately leaked to |11> must fail.
        leaked = np.eye(4, dtype=complex)[:, 3]
        self.assertGreater(leakage(leaked), 1e-8)
        self.assertFalse(decode_and_validate('11').hard_feasible)
        # A reversed register order silently swaps optimum and incumbent.
        self.assertNotEqual(decode_and_validate('01').objective_diagnostic,
                            decode_and_validate('10').objective_diagnostic)
        # Per-basis phase fits would miss this error; whole-operator fit catches it.
        relative_phase_error = np.diag([1, np.exp(.2j), 1, 1])
        self.assertGreater(operator_distance_upper_bound(relative_phase_error, np.eye(4)), 1e-7)
        # Invalid state's diagnostic -1 cannot replace the frozen phase extension 0.
        wrong_phase = np.diag(np.exp(-1j * math.pi / 2 * np.array([4, 1, 2, -1])))
        self.assertGreater(operator_distance_upper_bound(
            wrong_phase, phase_matrix(math.pi / 2)), 1e-7)
        # An identity-after-preparation circuit is not the accepted full circuit.
        gamma, beta = math.pi / 4, math.pi / (2 * math.sqrt(2))
        self.assertGreater(state_distance(INITIAL, full_state(gamma, beta)), 1e-6)


if __name__ == '__main__':
    unittest.main()
