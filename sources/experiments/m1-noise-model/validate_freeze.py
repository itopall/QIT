"""Validate the proposed NOISE_MODEL definition offline; never sample counts."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import qiskit
import qiskit_aer
from qiskit import QuantumCircuit, qasm2
from qiskit.circuit.library import CZGate, SXGate
from qiskit.quantum_info import average_gate_fidelity
from qiskit_aer.noise import NoiseModel, ReadoutError, depolarizing_error, thermal_relaxation_error


HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent.parent
EXPECTED_SOURCE = "3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662"
EXPECTED_FREEZE = "8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4"


def canonical_digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("utf-8")).hexdigest()


def load_json(path):
    return json.loads(path.read_text())


def require_finite(value, label, *, positive=False, nonnegative=False):
    assert isinstance(value, (int, float)) and math.isfinite(value), label
    if positive:
        assert value > 0, label
    if nonnegative:
        assert value >= 0, label
    return float(value)


def build_model(source, compact):
    """Explicit Aer 0.17.2 device-style gate model from retained local fields."""
    model = NoiseModel(basis_gates=["cz", "rz", "sx", "x"])
    qubits = source["qubit_properties"]
    props = source["instruction_properties"]
    used = {(item.operation.name, tuple(compact.find_bit(q).index for q in item.qubits))
            for item in compact.data if item.operation.name != "measure"}
    assert {name for name, _ in used} == {"cz", "rz", "sx", "x"}
    for name, qargs in sorted(used):
        key = name + "_" + "_".join(map(str, qargs))
        prop = props[key]
        assert prop["operation"] == name and prop["qargs"] == list(qargs)
        duration = require_finite(prop["duration_seconds"], key + ".duration", nonnegative=True)
        error = require_finite(prop["error_rate"], key + ".error", nonnegative=True)
        assert error <= 1
        if name == "rz":
            assert duration == error == 0
            continue
        relax = None
        for q in qargs:
            qp = qubits[str(q)]
            t1 = require_finite(qp["T1_seconds"], f"T1_{q}", positive=True)
            t2 = require_finite(qp["T2_seconds"], f"T2_{q}", positive=True)
            single = thermal_relaxation_error(t1, min(t2, 2 * t1), duration, 0)
            relax = single if relax is None else relax.expand(single)
        fidelity = average_gate_fidelity(relax)
        infidelity = 1 - fidelity
        channel = relax
        if error > infidelity:
            n = len(qargs)
            dim = 2 ** n
            e = min(error, dim / (dim + 1))
            p = dim * (e - infidelity) / (dim * fidelity - 1)
            p = min(max(p, 0), 4 ** n / (4 ** n - 1))
            channel = depolarizing_error(p, n).compose(relax)
        model.add_quantum_error(channel, name, list(qargs))
    for q in (0, 1):
        qp = qubits[str(q)]
        ip = props[f"measure_{q}"]
        assert ip["operation"] == "measure" and ip["qargs"] == [q]
        require_finite(ip["duration_seconds"], f"measure_{q}.duration", positive=True)
        p01 = require_finite(qp["prob_meas1_prep0"], f"p01_{q}", nonnegative=True)
        p10 = require_finite(qp["prob_meas0_prep1"], f"p10_{q}", nonnegative=True)
        assert p01 <= 1 and p10 <= 1
        assert math.isclose(ip["error_rate"], (p01 + p10) / 2, abs_tol=1e-12)
        model.add_readout_error(ReadoutError([[1 - p01, p01], [p10, 1 - p10]]), [q])
    return model, used


def main():
    source = load_json(HERE / "noise_source_snapshot.json")
    cfg = load_json(HERE / "noise_model_config.json")
    assert canonical_digest(source) == EXPECTED_SOURCE
    assert canonical_digest(cfg) == EXPECTED_FREEZE
    assert cfg["source"]["source_snapshot_digest"] == EXPECTED_SOURCE
    u = cfg["upstream"]
    targets = {
        "benchmark_config_digest": SOURCES / "QIT_M1_BENCHMARK_CONFIG.json",
        "parameter_lock_digest": SOURCES / "experiments/m1-parameter-lock/parameter_lock.json",
        "target_snapshot_digest": SOURCES / "experiments/m1-transpiled-resource/target_snapshot.json",
        "transpiler_config_digest": SOURCES / "experiments/m1-transpiled-resource/transpiler_config.json",
        "transpiled_resource_digest": SOURCES / "experiments/m1-transpiled-resource/transpiled_resource.json",
    }
    for key, path in targets.items():
        assert canonical_digest(load_json(path)) == u[key], key
    assert canonical_digest(load_json(SOURCES / "experiments/m1-ideal-shots/ideal_shots.json")["payload"]) == u["ideal_shots_result_digest"]
    assert hashlib.sha256((SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md").read_bytes()).hexdigest() == u["protocol_sha256"]
    full = load_json(targets["target_snapshot_digest"])
    assert source["backend_name"] == full["backend_name"] == "ibm_fez"
    assert source["calibration_timestamp_utc"] == full["calibration_timestamp_utc"]
    assert source["retrieval_timestamp_utc"] == full["retrieval_timestamp_utc"]
    assert source["qubit_properties"] == full["active_qubit_properties"]
    assert all(v == full["instruction_properties"][k] for k, v in source["instruction_properties"].items())
    assert qiskit.__version__ == cfg["model"]["qiskit_version"]
    assert qiskit_aer.__version__ == cfg["model"]["qiskit_aer_version"]

    qasm_path = (HERE / cfg["circuit"]["qasm_relative_path"]).resolve()
    assert hashlib.sha256(qasm_path.read_bytes()).hexdigest() == cfg["circuit"]["qasm_sha256"]
    original = qasm2.loads(qasm_path.read_text(), custom_instructions=[
        qasm2.CustomInstruction("sx", 0, 1, SXGate, builtin=True),
        qasm2.CustomInstruction("cz", 0, 2, CZGate, builtin=True),
    ])
    assert original.num_qubits == 156 and original.num_clbits == 2
    compact = QuantumCircuit(2, 2)
    for item in original.data:
        qs = [original.find_bit(q).index for q in item.qubits]
        cs = [original.find_bit(c).index for c in item.clbits]
        assert set(qs) <= {0, 1} and set(cs) <= {0, 1}
        compact.append(item.operation, qs, cs)
    operations = Counter(item.operation.name for item in compact.data)
    assert operations == Counter({"cz": 14, "rz": 44, "sx": 32, "x": 1, "measure": 2})
    assert compact.depth() == cfg["circuit"]["measured_depth"] == 69
    assert operations.get("swap", 0) == 0
    measurements = [(compact.find_bit(i.qubits[0]).index, compact.find_bit(i.clbits[0]).index)
                    for i in compact.data if i.operation.name == "measure"]
    assert sorted(measurements) == [(0, 0), (1, 1)]
    assert cfg["circuit"]["logical_to_physical"] == {"q0": 0, "q1": 1}
    assert cfg["circuit"]["physical_to_classical"] == {"0": 0, "1": 1}
    assert cfg["circuit"]["canonical_bit_order"] == "b_1b_0"
    # Qiskit counts for this two-bit register display c1c0. Reversal changes
    # raw 01 from the unique optimum (f=1) to incumbent 10 (f=2).
    decode = lambda bits: (int(bits[0]), int(bits[1]))
    assert decode("01") == (0, 1) and decode("10") == (1, 0)
    assert decode("01") != tuple(reversed(decode("01")))
    assert cfg["circuit"]["optimum"] == "01"

    frozen = load_json(SOURCES / "QIT_M1_BENCHMARK_CONFIG.json")
    assert cfg["sampling"]["seeds"] == frozen["sampling"]["noise_simulator_seeds"] == list(range(2026100601, 2026100613))
    assert cfg["sampling"]["repeats"] == 12
    assert cfg["sampling"]["shots_per_run"] == 256
    assert cfg["sampling"]["total_shots"] == 3072
    assert cfg["analysis"]["metrics"] == frozen["metrics"]
    assert cfg["analysis"]["statistics"] == frozen["statistics"]
    model, used = build_model(source, compact)
    assert ("cz", (1, 0)) in used or ("cz", (0, 1)) in used
    assert model._local_quantum_errors and len(model._local_readout_errors) == 2
    print("PASS: upstream digests, source subset, versions, QASM/resources, bit order, seeds, metrics")
    print("PASS: offline noise model constructed for used instructions and both readouts")
    print("source_digest=" + EXPECTED_SOURCE)
    print("freeze_digest=" + EXPECTED_FREEZE)
    print("NO NOISY SAMPLING EXECUTED")


if __name__ == "__main__":
    main()
