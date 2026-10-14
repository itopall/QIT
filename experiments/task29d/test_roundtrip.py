"""Focused regression for the retained Task 29D OpenQASM2 evidence."""

import json
from pathlib import Path

import numpy as np
from qiskit import qasm2, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from experiments.task29b.offline import FIXTURES, build
from experiments.task29d.run import QAOA_SEED, TRANSPILE_SEED, circuits, run


RECORD = Path(__file__).with_name("result.json")


def test_recorded_qasm2_direct_roundtrip():
    evidence = json.loads(RECORD.read_text())
    parsed = qasm2.loads(evidence["compiled_openqasm2"])
    problem = json.loads((FIXTURES / "base" / "canonical.json").read_text())
    model = build(problem, 10)
    original = transpile(circuits(model)[3], basis_gates=["u3", "cx"],
                         optimization_level=0, seed_transpiler=TRANSPILE_SEED)
    assert dict(parsed.count_ops()) == dict(original.count_ops())
    assert dict(parsed.count_ops()) == evidence["resources"]["compiled_gate_counts"]
    assert parsed.depth() == original.depth() == evidence["resources"]["compiled_depth"]
    assert evidence["provenance"]["qasm2_omitted_global_phase_radians"] == float(
        original.global_phase)
    assert [(parsed.find_bit(item.qubits[0]).index, parsed.find_bit(item.clbits[0]).index)
            for item in parsed.data if item.operation.name == "measure"] == [
                (original.find_bit(item.qubits[0]).index,
                 original.find_bit(item.clbits[0]).index)
                for item in original.data if item.operation.name == "measure"]
    original_vector = Statevector.from_instruction(
        original.remove_final_measurements(inplace=False)).data
    parsed_vector = Statevector.from_instruction(
        parsed.remove_final_measurements(inplace=False)).data
    assert np.max(np.abs(original_vector - np.exp(
        1j * evidence["resources"]["compiled_global_phase_radians"])
        * parsed_vector)) < 1e-12
    memory = AerSimulator(method="statevector").run(
        parsed, shots=4096, memory=True, seed_simulator=QAOA_SEED).result().get_memory()
    assert memory == evidence["qaoa"]["ordered_bitstrings"]


def test_frozen_science_replay():
    evidence = json.loads(RECORD.read_text())
    repeated = run()
    assert repeated["validation"]["basis_states"] == 2048
    assert repeated["validation"]["maximum_energy_deviation"] == 0
    assert repeated["validation"]["mixer_tested_onehot_basis_states"] == 54
    assert repeated["validation"]["qasm2_direct_roundtrip"] is True
    assert repeated["qaoa"] == evidence["qaoa"]
    assert repeated["uniform"] == evidence["uniform"]
    assert repeated["comparison"] == evidence["comparison"]
    assert repeated["qaoa"]["valid"] == 403
    assert repeated["uniform"]["valid"] == 1833
