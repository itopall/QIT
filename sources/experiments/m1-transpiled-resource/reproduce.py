"""Reproduce M1 TRANSPILED_RESOURCE evidence against frozen target snapshot."""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from pathlib import Path
import sys

import qiskit
from qiskit import QuantumCircuit, qasm2, transpile
from qiskit.circuit import Parameter
from qiskit.circuit.library import CZGate, IGate, Measure, Reset, RZGate, SXGate, XGate
from qiskit.quantum_info import Statevector
from qiskit.transpiler import InstructionProperties, Target

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
IMPL_DIR = REPO_ROOT / "implementations" / "m1_gate_level"
sys.path.insert(0, str(IMPL_DIR))

import gate_circuits
import validation_metrics

# Expected canonical digests
EXPECTED_TARGET_SNAPSHOT_DIGEST = "dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0"
EXPECTED_TRANSPILER_CONFIG_DIGEST = "7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8"
EXPECTED_TRANSPILED_RESOURCE_DIGEST = "2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4"
EXPECTED_PARAMETER_LOCK_DIGEST = "8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25"


def canonical_bytes(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def build_target_from_snapshot(snapshot: dict) -> Target:
    num_qubits = snapshot["num_qubits"]
    target = Target(num_qubits=num_qubits)
    inst_props = snapshot["instruction_properties"]

    # Single-qubit fixed operations
    for op_name, gate_cls in [("x", XGate), ("sx", SXGate), ("measure", Measure), ("id", IGate), ("reset", Reset)]:
        props_map = {}
        for q in range(num_qubits):
            k = f"{op_name}_{q}"
            if k in inst_props:
                p = inst_props[k]
                props_map[(q,)] = InstructionProperties(
                    duration=p["duration_seconds"], error=p["error_rate"]
                )
            else:
                props_map[(q,)] = None
        target.add_instruction(gate_cls(), props_map)

    # Single-qubit parameterized RZ
    rz_props = {}
    for q in range(num_qubits):
        k = f"rz_{q}"
        if k in inst_props:
            p = inst_props[k]
            rz_props[(q,)] = InstructionProperties(
                duration=p["duration_seconds"], error=p["error_rate"]
            )
        else:
            rz_props[(q,)] = None
    target.add_instruction(RZGate(Parameter("lambda")), rz_props)

    # Two-qubit CZ
    cz_props = {}
    for edge in snapshot["coupling_map"]:
        k = f"cz_{edge[0]}_{edge[1]}"
        if k in inst_props:
            p = inst_props[k]
            cz_props[tuple(edge)] = InstructionProperties(
                duration=p["duration_seconds"], error=p["error_rate"]
            )
        else:
            cz_props[tuple(edge)] = None
    target.add_instruction(CZGate(), cz_props)

    return target


def run():
    # 1. Load target snapshot
    snapshot_path = ROOT / "target_snapshot.json"
    with open(snapshot_path) as f:
        snapshot = json.load(f)
    snapshot_digest = hashlib.sha256(canonical_bytes(snapshot)).hexdigest()
    assert snapshot_digest == EXPECTED_TARGET_SNAPSHOT_DIGEST, f"Snapshot mismatch: {snapshot_digest}"

    # 2. Load transpiler config
    config_path = ROOT / "transpiler_config.json"
    with open(config_path) as f:
        config = json.load(f)
    config_digest = hashlib.sha256(canonical_bytes(config)).hexdigest()
    assert config_digest == EXPECTED_TRANSPILER_CONFIG_DIGEST, f"Config mismatch: {config_digest}"
    assert config["target_snapshot_digest"] == snapshot_digest
    assert qiskit.__version__ == config["qiskit_version"] == snapshot["qiskit_version"] == "2.5.2"
    assert config["transpiler_entry_point"] == "qiskit.compiler.transpile"
    assert config["explicit_transpile_kwargs"] == ["target", "optimization_level", "seed_transpiler"]
    assert config["null_method_semantics"] == "keyword omitted; Qiskit 2.5.2 API default None"
    assert all(config[key] is None for key in ("layout_method", "routing_method", "translation_method", "initial_layout"))
    signature = inspect.signature(transpile)
    assert all(signature.parameters[key].default is None for key in ("layout_method", "routing_method", "translation_method", "initial_layout"))

    # 3. Verify Parameter Lock digest
    lock_path = REPO_ROOT / "experiments" / "m1-parameter-lock" / "parameter_lock.json"
    with open(lock_path) as f:
        lock_data = json.load(f)
    lock_digest = hashlib.sha256(canonical_bytes(lock_data)).hexdigest()
    assert lock_digest == EXPECTED_PARAMETER_LOCK_DIGEST, f"Parameter lock mismatch: {lock_digest}"
    assert config["parameter_point"]["parameter_lock_digest"] == lock_digest
    assert math.isclose(config["parameter_point"]["gamma_radians"], lock_data["selected_parameter_point"]["gamma_radians"], abs_tol=0, rel_tol=0)
    assert math.isclose(config["parameter_point"]["beta_radians"], lock_data["selected_parameter_point"]["beta_radians"], abs_tol=0, rel_tol=0)

    # 4. Reconstruct target from snapshot
    target = build_target_from_snapshot(snapshot)

    # 5. Generate logical circuit
    gamma = config["parameter_point"]["gamma_radians"]
    beta = config["parameter_point"]["beta_radians"]
    qc_meas = gate_circuits.full_circuit(gamma, beta, measure=True)
    qc_nomeas = gate_circuits.full_circuit(gamma, beta, measure=False)

    # Verify logical resources
    assert qc_meas.count_ops()["cx"] == 14
    assert qc_meas.depth() == 31
    assert qc_nomeas.depth() == 30

    # 6. Transpile
    # These are the original call's only explicit keyword arguments. Method and
    # initial-layout keywords are omitted, leaving Qiskit 2.5.2 defaults in force.
    transpile_kwargs = {
        "target": target,
        "optimization_level": config["optimization_level"],
        "seed_transpiler": config["seed_transpiler"],
    }
    assert list(transpile_kwargs) == config["explicit_transpile_kwargs"]
    tqc = transpile(qc_meas, **transpile_kwargs)
    saved_qasm = (ROOT / "transpiled_circuit.qasm").read_text()
    assert qasm2.dumps(tqc) == saved_qasm, "Saved physical QASM differs from reproduction"

    # Verify physical resources
    ops = dict(tqc.count_ops())
    assert ops.get("cz", 0) == 14, f"Expected 14 CZ, got {ops.get('cz')}"
    assert ops.get("sx", 0) == 32, f"Expected 32 SX, got {ops.get('sx')}"
    assert ops.get("rz", 0) == 44, f"Expected 44 RZ, got {ops.get('rz')}"
    assert ops.get("x", 0) == 1, f"Expected 1 X, got {ops.get('x')}"
    assert ops.get("measure", 0) == 2, f"Expected 2 measure, got {ops.get('measure')}"
    assert tqc.depth() == 69, f"Expected depth 69, got {tqc.depth()}"
    assert ops.get("swap", 0) == 0, f"Expected 0 SWAP, got {ops.get('swap')}"

    # Verify layout
    initial_layout = {f"q[{i}]": tqc.layout.initial_layout[q] for i, q in enumerate(qc_meas.qubits)}
    physical_to_logical = {physical: i for i, physical in enumerate(initial_layout.values())}
    assert len(physical_to_logical) == 2, f"Unexpected layout: {initial_layout}"
    measurement_mapping = [
        {"physical_qubit": tqc.find_bit(inst.qubits[0]).index, "clbit": tqc.find_bit(inst.clbits[0]).index}
        for inst in tqc.data if inst.operation.name == "measure"
    ]
    assert sorted((physical_to_logical[item["physical_qubit"]], item["clbit"]) for item in measurement_mapping) == [(0, 0), (1, 1)]

    # Verify semantic equivalence on active physical qubits
    qc_2q = QuantumCircuit(2)
    for inst in tqc.data:
        if inst.operation.name != "measure":
            q_indices = [tqc.find_bit(q).index for q in inst.qubits]
            assert all(q in physical_to_logical for q in q_indices), f"Instruction on unexpected qubit: {q_indices}"
            qc_2q.append(inst.operation, [qc_2q.qubits[physical_to_logical[i]] for i in q_indices])
    qc_2q.global_phase = tqc.global_phase

    psi_logical = Statevector.from_instruction(qc_nomeas).data
    psi_transpiled = Statevector.from_instruction(qc_2q).data

    d_state = validation_metrics.state_distance(psi_transpiled, psi_logical)
    tv = validation_metrics.total_variation(psi_transpiled, psi_logical)

    assert d_state < 1e-12, f"State distance too large: {d_state}"
    assert tv < 1e-12, f"Total variation too large: {tv}"
    probabilities = Statevector.from_instruction(qc_2q).probabilities()
    for i, state in enumerate(("00", "01", "10", "11")):
        assert math.isclose(probabilities[i], lock_data["selection_metrics"][f"p_{state}"], abs_tol=1e-12), state

    # 7. Verify transpiled resource artifact
    resource_path = ROOT / "transpiled_resource.json"
    with open(resource_path) as f:
        resource = json.load(f)
    resource_digest = hashlib.sha256(canonical_bytes(resource)).hexdigest()
    assert resource_digest == EXPECTED_TRANSPILED_RESOURCE_DIGEST, f"Resource digest mismatch: {resource_digest}"
    assert resource["target_snapshot_digest"] == snapshot_digest
    assert resource["transpiler_config_digest"] == config_digest
    assert resource["backend_name"] == config["backend_name"] == snapshot["backend_name"]
    physical = resource["physical_circuit"]
    assert physical["target_num_qubits"] == target.num_qubits
    assert physical["virtual_to_physical_layout"] == initial_layout
    assert physical["active_physical_qubits"] == sorted(physical_to_logical)
    assert physical["measurement_mapping"] == measurement_mapping
    assert physical["op_counts"] == ops
    assert physical["depth_measured"] == tqc.depth()
    assert physical["total_quantum_gates"] == sum(count for name, count in ops.items() if name != "measure")
    assert physical["swap_count"] == ops.get("swap", 0)
    assert math.isclose(resource["validation"]["semantic_state_distance"], d_state, abs_tol=1e-14)
    assert math.isclose(resource["validation"]["semantic_total_variation"], tv, abs_tol=1e-14)

    print("TARGET_SNAPSHOT_DIGEST", snapshot_digest)
    print("TRANSPILER_CONFIG_DIGEST", config_digest)
    print("TRANSPILED_RESOURCE_DIGEST", resource_digest)
    print("PARAMETER_LOCK_DIGEST", lock_digest)
    print("BACKEND_NAME", snapshot["backend_name"])
    print("NUM_PHYSICAL_QUBITS", snapshot["num_qubits"])
    print("QASM_EXACT_MATCH", True)
    print("EXPLICIT_TRANSPILE_KWARGS", config["explicit_transpile_kwargs"])
    print("VIRTUAL_TO_PHYSICAL_LAYOUT", initial_layout)
    print("MEASUREMENT_MAPPING", measurement_mapping)
    print("ACTIVE_PHYSICAL_QUBITS", physical["active_physical_qubits"])
    print("NATIVE_2Q_GATES_CX", 14)
    print("PHYSICAL_2Q_GATES_CZ", 14)
    print("PHYSICAL_1Q_GATES", ops.get("sx", 0) + ops.get("rz", 0) + ops.get("x", 0))
    print("PHYSICAL_MEASUREMENTS", 2)
    print("PHYSICAL_DEPTH", tqc.depth())
    print("SWAP_COUNT", 0)
    print("SEMANTIC_D_STATE", f"{d_state:.2e}")
    print("SEMANTIC_TV", f"{tv:.2e}")
    print("PROBABILITIES_B1B0", {state: float(probabilities[i]) for i, state in enumerate(("00", "01", "10", "11"))})
    print("STATUS", "SUCCESS_TRANSPILED_RESOURCE")


if __name__ == "__main__":
    run()
