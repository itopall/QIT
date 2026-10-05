"""Offline and read-only readiness validation for QIT M1 REAL_QPU execution freeze."""
from __future__ import annotations

import hashlib
import json
import math
import platform
import sys
from pathlib import Path

import qiskit
import qiskit_ibm_runtime
from qiskit import qasm2
from qiskit.circuit.library import CZGate, SXGate
from qiskit.primitives.containers import SamplerPub
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
from qiskit_ibm_runtime.sampler import validate_classical_registers
import qiskit_ibm_runtime.base_primitive as bp

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent.parent
sys.path.insert(0, str(SOURCES / "implementations/m1_gate_level"))
from candidate_validation import decode_and_validate  # noqa: E402
from gate_circuits import counts_key_to_canonical  # noqa: E402

EXPECTED_CANONICAL_HEAD = "6237c55f519f8a34f29a170379fb8e189b19ba55"
EXPECTED_PROTOCOL = "359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884"
EXPECTED_CONFIG = "1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16"
EXPECTED_INSTANCE = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
EXPECTED_LOCK = "8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25"
EXPECTED_TRANSPILED_RESOURCE = "2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4"
EXPECTED_QASM = "43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564"
EXPECTED_IDEAL_SHOTS = "b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1"
EXPECTED_NOISE_FREEZE = "8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4"
EXPECTED_NOISE_RESULT = "20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54"

EXPECTED_BACKEND_SNAPSHOT = "ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be"
EXPECTED_EXECUTION_CONFIG = "f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2"

BASIS = ("00", "01", "10", "11")


def canonical_digest(obj: object) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    print("=== QIT M1 REAL_QPU Readiness & Execution Freeze Validation ===")

    # 1. Upstream Evidence Verification
    print("1. Verifying upstream evidence digests...")
    protocol_sha = file_sha256(SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md")
    assert protocol_sha == EXPECTED_PROTOCOL, f"Protocol mismatch: {protocol_sha}"

    config_digest = canonical_digest(load_json(SOURCES / "QIT_M1_BENCHMARK_CONFIG.json"))
    assert config_digest == EXPECTED_CONFIG, f"Config mismatch: {config_digest}"

    lock_digest = canonical_digest(load_json(SOURCES / "experiments/m1-parameter-lock/parameter_lock.json"))
    assert lock_digest == EXPECTED_LOCK, f"Lock mismatch: {lock_digest}"

    transpiled_digest = canonical_digest(load_json(SOURCES / "experiments/m1-transpiled-resource/transpiled_resource.json"))
    assert transpiled_digest == EXPECTED_TRANSPILED_RESOURCE, f"Transpiled resource mismatch: {transpiled_digest}"

    qasm_sha = file_sha256(SOURCES / "experiments/m1-transpiled-resource/transpiled_circuit.qasm")
    assert qasm_sha == EXPECTED_QASM, f"QASM mismatch: {qasm_sha}"

    ideal_shots_json = load_json(SOURCES / "experiments/m1-ideal-shots/ideal_shots.json")
    ideal_shots_digest = canonical_digest(ideal_shots_json["payload"])
    assert ideal_shots_digest == EXPECTED_IDEAL_SHOTS, f"Ideal shots mismatch: {ideal_shots_digest}"

    noise_freeze_digest = canonical_digest(load_json(SOURCES / "experiments/m1-noise-model/noise_model_config.json"))
    assert noise_freeze_digest == EXPECTED_NOISE_FREEZE, f"Noise freeze mismatch: {noise_freeze_digest}"

    noise_res_json = load_json(SOURCES / "experiments/m1-noise-model/noise_model_result.json")
    noise_res_digest = canonical_digest(noise_res_json["payload"])
    assert noise_res_digest == EXPECTED_NOISE_RESULT, f"Noise result mismatch: {noise_res_digest}"
    print("   PASS: All upstream evidence digests verified.")

    # 2. Candidate Artifacts Verification
    print("2. Verifying candidate readiness freeze artifacts...")
    backend_snapshot = load_json(HERE / "backend_readiness_snapshot.json")
    computed_backend_digest = canonical_digest(backend_snapshot)
    assert computed_backend_digest == EXPECTED_BACKEND_SNAPSHOT, f"Backend snapshot mismatch: {computed_backend_digest}"

    exec_config = load_json(HERE / "real_qpu_execution_config.json")
    computed_config_digest = canonical_digest(exec_config)
    assert computed_config_digest == EXPECTED_EXECUTION_CONFIG, f"Execution config mismatch: {computed_config_digest}"
    print(f"   PASS: Backend readiness snapshot digest: {computed_backend_digest}")
    print(f"   PASS: Real QPU execution config digest:  {computed_config_digest}")

    # 3. Environment & Pinned Toolchain Verification
    print("3. Verifying local toolchain versions...")
    assert qiskit.__version__ == "2.5.2", f"Qiskit version mismatch: {qiskit.__version__}"
    assert qiskit_ibm_runtime.__version__ == "0.49.0", f"Runtime version mismatch: {qiskit_ibm_runtime.__version__}"
    print(f"   PASS: Python {platform.python_version()}, Qiskit {qiskit.__version__}, qiskit-ibm-runtime {qiskit_ibm_runtime.__version__}")

    # 4. Circuit Parsing and Resource Verification
    print("4. Verifying circuit structure and resources...")
    qasm_text = (SOURCES / "experiments/m1-transpiled-resource/transpiled_circuit.qasm").read_text()
    circuit = qasm2.loads(qasm_text, custom_instructions=[
        qasm2.CustomInstruction("sx", 0, 1, SXGate, builtin=True),
        qasm2.CustomInstruction("cz", 0, 2, CZGate, builtin=True)
    ])
    assert circuit.num_qubits == 156, f"Expected 156 qubits, got {circuit.num_qubits}"
    assert circuit.num_clbits == 2, f"Expected 2 clbits, got {circuit.num_clbits}"
    ops = circuit.count_ops()
    assert ops.get("cz") == 14, f"Expected 14 CZ, got {ops.get('cz')}"
    assert ops.get("sx") == 32, f"Expected 32 SX, got {ops.get('sx')}"
    assert ops.get("rz") == 44, f"Expected 44 RZ, got {ops.get('rz')}"
    assert ops.get("x") == 1, f"Expected 1 X, got {ops.get('x')}"
    assert ops.get("measure") == 2, f"Expected 2 measurements, got {ops.get('measure')}"

    # Verify physical qubit mapping
    measured_pairs = [
        (circuit.find_bit(i.qubits[0]).index, circuit.find_bit(i.clbits[0]).index)
        for i in circuit.data if i.operation.name == "measure"
    ]
    assert measured_pairs == [(0, 0), (1, 1)], f"Unexpected measurement mapping: {measured_pairs}"
    print("   PASS: Circuit ops, layout, and measurements verified.")

    # 5. Read-Only Backend & ISA Compatibility
    print("5. Verifying live backend readiness and ISA compliance (read-only)...")
    service = QiskitRuntimeService()
    backend = service.backend("ibm_fez")
    assert backend.name == "ibm_fez"
    status = backend.status()
    assert status.operational is True, "ibm_fez is not operational"
    assert status.status_msg == "active", f"Status msg: {status.status_msg}"

    # ISA validation
    coerced_pubs = [SamplerPub.coerce((circuit, None, 256))]
    validate_classical_registers(coerced_pubs)
    bp.validate_isa_circuits([pub.circuit for pub in coerced_pubs], backend.target)
    backend.check_faulty(circuit)
    print("   PASS: Live target ISA check and faulty qubit check passed.")

    # Check account quota / limits
    usage = service.usage()
    assert usage["usage_limit_reached"] is False, "Usage limit already reached"
    assert usage["usage_remaining_seconds"] > 0, "No remaining runtime seconds"
    print(f"   PASS: Account usage remaining: {usage['usage_remaining_seconds']}s / {usage['usage_limit_seconds']}s limit.")

    # 6. Result Decoding & Independent Validator Checks
    print("6. Verifying result decoding, validator, and reversed-bit rejection...")
    for index, bitstring in enumerate(BASIS):
        # Convert raw c1c0 key to canonical b1b0
        canonical_b = counts_key_to_canonical(bitstring, register_order="c1c0")
        assert canonical_b == bitstring
        val = decode_and_validate(canonical_b)
        assert (val.x_a, val.x_b) == (index >> 1, index & 1)
        assert val.hard_feasible == (bitstring != "11")
        assert val.objective_diagnostic == (4 - 2 * (index >> 1) - 3 * (index & 1))
        assert val.accept_improvement == (bitstring == "01")

    # Reversed order rejection test
    try:
        counts_key_to_canonical("01", register_order="c0c1")
    except ValueError as e:
        assert "INVALID_BIT_ORDER" in str(e)
    else:
        raise AssertionError("Reversed register order c0c1 was not rejected!")

    # Invalid bit length rejection test
    try:
        counts_key_to_canonical("001", register_order="c1c0")
    except ValueError as e:
        assert "INVALID_BIT_LENGTH" in str(e)
    else:
        raise AssertionError("Invalid bit length was not rejected!")

    # Invalid codeword rejection test
    try:
        counts_key_to_canonical("02", register_order="c1c0")
    except ValueError as e:
        assert "INVALID_CODEWORD" in str(e)
    else:
        raise AssertionError("Invalid codeword was not rejected!")

    print("   PASS: Result decoding, independent validator, and reversed-order rejection verified.")

    print("\nALL READINESS CHECKS PASSED.")
    print("Zero hardware jobs submitted.")
    print("Zero shots consumed.")
    print(f"Readiness execution config digest: {computed_config_digest}")


if __name__ == "__main__":
    main()
