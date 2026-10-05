"""Execute the accepted M1 validation protocol and write reproducible reports."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import re
import sys

import numpy as np
from qiskit.quantum_info import Operator, Statevector

from abstract_reference import (
    BASIS, H_C, H_M, INITIAL, P_F, full_state,
    mixer_closed_form, mixer_matrix, phase_diagonal, phase_matrix,
)
from candidate_validation import decode_and_validate
from gate_circuits import (
    counts_key_to_canonical, full_circuit, mixer_circuit,
    phase_circuit, preparation_circuit, statevector_index_to_canonical,
)
from validation_metrics import (
    complex_vector_json, leakage, operator_distance_upper_bound,
    state_distance, total_variation,
)


ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
CANONICAL = Path("/home/vest/QIT/sources")
SPEC_SHA256 = "ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08"
INSTANCE_DIGEST = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
FIXTURE_SHA256 = "977293d93ed5aef7d946b322eab8dc72b5c7d9bf2ac3320789519451beb572d6"
THRESHOLDS = {
    "d_prep": 1e-7,
    "d_op_mixer": 1e-7,
    "d_op_phase": 1e-7,
    "leakage": 1e-8,
    "d_state_full": 1e-6,
    "tv_full": 1e-6,
    "reference_self_check": 1e-12,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")


def beta_grid() -> list[float]:
    root2 = math.sqrt(2)
    return [0, math.pi / (4 * root2), math.pi / (2 * root2),
            math.pi / root2, 3 * math.pi / (2 * root2)]


def gamma_grid() -> list[float]:
    return [0, math.pi / 4, math.pi / 2, math.pi, 3 * math.pi / 2]


def extra_pairs() -> list[tuple[float, float]]:
    return [
        (2 * math.pi * ((7 * k) % 23) / 23,
         (2 * math.pi / math.sqrt(2)) * ((11 * k) % 29) / 29)
        for k in range(1, 21)
    ]


def resources(circuit, segment: str) -> dict:
    counts = {name: int(count) for name, count in circuit.count_ops().items()}
    two_qubit = sum(1 for item in circuit.data if item.operation.num_qubits == 2)
    unitary = circuit.remove_final_measurements(inplace=False)
    return {
        "segment": segment,
        "logical_data_qubits": 2,
        "ancilla_qubits": 0,
        "classical_bits": circuit.num_clbits,
        "untranspiled_gate_counts": counts,
        "untranspiled_two_qubit_gate_count": two_qubit,
        "unitary_depth": unitary.depth(),
        "total_depth_including_measurement": circuit.depth(),
        "operation_count": sum(counts.values()),
        "postselection": False,
        "synthesis_method": "exact bright/dark basis changes and zero-controlled RX" if segment == "mixer" else None,
        "trotter_steps": 0,
        "basis_change_blocks": 2 if segment == "mixer" else None,
        "central_controlled_rx_blocks": 1 if segment == "mixer" else None,
        "duration_s": None,
        "duration_missing_reason": "not_measured_no_timed_backend",
    }


class Recorder:
    def __init__(self):
        self.pass_count = 0
        self.fail_count = 0
        self.counts = Counter()
        self.maxima = {}
        self.failures = []

    def limit(self, name: str, value: float, threshold: float, context: str) -> None:
        finite = math.isfinite(value)
        passed = finite and value <= threshold
        self.counts[name] += 1
        self.pass_count += int(passed)
        self.fail_count += int(not passed)
        current = self.maxima.get(name)
        if current is None or value > current["value"]:
            self.maxima[name] = {"value": value, "context": context, "threshold": threshold}
        if not passed:
            self.failures.append({"name": name, "value": value, "threshold": threshold, "context": context})

    def boolean(self, name: str, passed: bool, context: str) -> None:
        self.counts[name] += 1
        self.pass_count += int(passed)
        self.fail_count += int(not passed)
        if not passed:
            self.failures.append({"name": name, "context": context})


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    rec = Recorder()
    now = datetime.now(timezone.utc).isoformat()
    spec_path = CANONICAL / "QIT_QUANTUM_CORE_M1_SPEC.md"
    rec.boolean("accepted_spec_digest", sha256_file(spec_path) == SPEC_SHA256, str(spec_path))
    fixture_match = re.search(r"```json\n(.*?)\n```", spec_path.read_text(), re.S)
    fixture_canonical = False
    fixture_digest_valid = False
    if fixture_match:
        fixture_wire = fixture_match.group(1)
        try:
            fixture_canonical = (
                json.dumps(json.loads(fixture_wire), sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True, allow_nan=False) == fixture_wire
            )
            fixture_digest_valid = hashlib.sha256(fixture_wire.encode("utf-8")).hexdigest() == FIXTURE_SHA256
        except (ValueError, TypeError):
            pass
    rec.boolean("reference_fixture_canonical_json", fixture_canonical, str(spec_path))
    rec.boolean("reference_fixture_digest", fixture_digest_valid, str(spec_path))
    rec.boolean("hamiltonian_hermiticity", np.array_equal(H_M, H_M.conj().T), "H_M")
    rec.boolean("mixer_cubic_identity", np.array_equal(H_M @ H_M @ H_M, 2 * H_M), "H_M^3=2H_M")
    rec.boolean("mixer_preservation_commutator", np.array_equal(H_M @ P_F, P_F @ H_M), "[H_M,P_F]=0")
    rec.boolean("phase_preservation_commutator", np.array_equal(H_C @ P_F, P_F @ H_C), "[H_C,P_F]=0")
    rec.boolean("canonical_index_mapping",
                [statevector_index_to_canonical(i) for i in range(4)] == list(BASIS), "statevector index 0..3")
    rec.boolean("qiskit_counts_manifest",
                [counts_key_to_canonical(s) for s in BASIS] == list(BASIS), "c1c0 -> b1b0")
    for bitstring in BASIS:
        decoded = decode_and_validate(bitstring)
        rec.boolean("independent_validator",
                    decoded.hard_feasible == (bitstring != "11") and
                    decoded.accept_improvement == (bitstring == "01"), bitstring)

    prep = preparation_circuit()
    prep_state = Statevector.from_instruction(prep).data
    rec.boolean("deterministic_preparation_structure",
                prep.num_qubits == 2 and prep.num_clbits == 0 and
                not any(item.operation.name in {"measure", "reset"} for item in prep.data), "preparation")
    rec.limit("d_prep", state_distance(prep_state, INITIAL), THRESHOLDS["d_prep"], "|00> input")
    rec.limit("leakage", leakage(prep_state), THRESHOLDS["leakage"], "post-preparation")

    beta_values = beta_grid() + [beta for _, beta in extra_pairs()]
    gamma_values = gamma_grid() + [gamma for gamma, _ in extra_pairs()]
    basis_vectors = [np.eye(4, dtype=complex)[:, i] for i in range(4)]
    relative_inputs = [
        np.array([1, 1, 0, 0], dtype=complex) / math.sqrt(2),
        np.array([0, 1, 1j, 0], dtype=complex) / math.sqrt(2),
    ]

    for index, beta in enumerate(beta_values):
        context = f"mixer beta[{index}]={beta:.17g}"
        reference = mixer_matrix(beta)
        gate = Operator(mixer_circuit(beta)).data
        rec.limit("reference_self_check", float(np.linalg.norm(reference - mixer_closed_form(beta), 2)),
                  THRESHOLDS["reference_self_check"], context)
        rec.limit("d_op_mixer", operator_distance_upper_bound(gate, reference),
                  THRESHOLDS["d_op_mixer"], context)
        for label, vector in [(f"basis_{i}", v) for i, v in enumerate(basis_vectors)] + [
            ("relative_real", relative_inputs[0]), ("relative_complex", relative_inputs[1])
        ]:
            rec.limit("mixer_input_state_distance", state_distance(gate @ vector, reference @ vector),
                      THRESHOLDS["d_op_mixer"], context + " " + label)
            if abs(vector[3]) < 1e-14:
                rec.limit("leakage", leakage(gate @ vector), THRESHOLDS["leakage"], context + " " + label)
        rec.limit("outside_11_mixer_identity", state_distance(gate[:, 3], basis_vectors[3]),
                  THRESHOLDS["d_op_mixer"], context)

    for index, gamma in enumerate(gamma_values):
        context = f"phase gamma[{index}]={gamma:.17g}"
        reference = phase_matrix(gamma)
        gate = Operator(phase_circuit(gamma)).data
        rec.limit("reference_self_check", float(np.linalg.norm(reference - phase_diagonal(gamma), 2)),
                  THRESHOLDS["reference_self_check"], context)
        rec.limit("d_op_phase", operator_distance_upper_bound(gate, reference),
                  THRESHOLDS["d_op_phase"], context)
        rec.limit("outside_11_phase_identity", abs(gate[3, 3] - 1),
                  THRESHOLDS["d_op_phase"], context)

    pairs = [(gamma, beta) for gamma in gamma_grid() for beta in beta_grid()] + extra_pairs()
    abstract_cases, gate_cases, full_case_metrics = [], [], []
    for index, (gamma, beta) in enumerate(pairs):
        case_id = f"p1-{index:02d}"
        reference_phase_state = phase_matrix(gamma) @ INITIAL
        gate_phase_state = Operator(phase_circuit(gamma)).data @ prep_state
        reference = full_state(gamma, beta)
        gate = Statevector.from_instruction(full_circuit(gamma, beta)).data
        d_state = state_distance(gate, reference)
        tv = total_variation(gate, reference)
        l_phase = leakage(gate_phase_state)
        l_full = leakage(gate)
        rec.limit("phase_intermediate_state_distance", state_distance(gate_phase_state, reference_phase_state),
                  THRESHOLDS["d_state_full"], case_id)
        rec.limit("leakage", l_phase, THRESHOLDS["leakage"], case_id + " post-phase")
        rec.limit("leakage", l_full, THRESHOLDS["leakage"], case_id + " full")
        rec.limit("d_state_full", d_state, THRESHOLDS["d_state_full"], case_id)
        rec.limit("tv_full", tv, THRESHOLDS["tv_full"], case_id)
        common = {"case_id": case_id, "gamma": gamma, "beta": beta, "basis": list(BASIS)}
        abstract_cases.append({**common, "statevector_re_im": complex_vector_json(reference),
                               "probabilities": [float(abs(x) ** 2) for x in reference]})
        gate_cases.append({**common, "statevector_re_im": complex_vector_json(gate),
                           "probabilities": [float(abs(x) ** 2) for x in gate]})
        full_case_metrics.append({"case_id": case_id, "gamma": gamma, "beta": beta,
                                  "d_state": d_state, "tv": tv, "leakage_post_phase": l_phase,
                                  "leakage_full": l_full})

    beta_period = 2 * math.pi / math.sqrt(2)
    for label, gate, target in (
        ("mixer_boundary", Operator(mixer_circuit(beta_period)).data, np.eye(4)),
        ("phase_boundary", Operator(phase_circuit(2 * math.pi)).data, np.eye(4)),
        ("mixer_shift_periodicity", Operator(mixer_circuit(.37 + beta_period)).data,
         Operator(mixer_circuit(.37)).data),
        ("phase_shift_periodicity", Operator(phase_circuit(.61 + 2 * math.pi)).data,
         Operator(phase_circuit(.61)).data),
    ):
        rec.limit("boundary_periodicity", operator_distance_upper_bound(gate, target), 1e-7, label)

    negative = {}
    leaked = np.eye(4, dtype=complex)[:, 3]
    negative["leakage_and_validator_rejection"] = (
        leakage(leaked) > THRESHOLDS["leakage"] and not decode_and_validate("11").hard_feasible)
    negative["wrong_endian_01_10_swap"] = (
        decode_and_validate("01").objective_diagnostic != decode_and_validate("10").objective_diagnostic)
    relative_phase_error = np.diag([1, np.exp(.2j), 1, 1])
    negative["basiswise_global_phase_false_positive"] = (
        operator_distance_upper_bound(relative_phase_error, np.eye(4)) > 1e-7)
    wrong_phase = np.diag(np.exp(-1j * math.pi / 2 * np.array([4, 1, 2, -1])))
    negative["diagnostic_minus_one_phase_extension"] = (
        operator_distance_upper_bound(wrong_phase, phase_matrix(math.pi / 2)) > 1e-7)
    negative["preparation_only_instead_of_full"] = (
        state_distance(INITIAL, full_state(math.pi / 4, math.pi / (2 * math.sqrt(2)))) > 1e-6)
    for name, detected in negative.items():
        rec.boolean("negative_fixture_detection", detected, name)

    source_hashes = {
        name: sha256_file(ROOT / name)
        for name in ("gate_circuits.py", "abstract_reference.py", "candidate_validation.py",
                     "validation_metrics.py", "run_validation.py", "test_gate_level.py")
    }
    canonical_hashes = {
        name: sha256_file(CANONICAL / name)
        for name in ("AGENTS.md", "PROJECT_STATE.md", "QIT_ARCHITECTURE_M1_SPEC.md",
                     "QIT_M1_REFERENCE_INSTANCE_SPEC.md", "QIT_QUANTUM_CORE_M1_SPEC.md",
                     "workstreams/quantum-core/STATE.md")
    }
    environment = {
        "recorded_at_utc": now,
        "python": sys.version,
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "versions": {package: importlib.metadata.version(package) for package in
                     ("qiskit", "qiskit-aer", "numpy", "scipy")},
        "source_sha256": source_hashes,
        "canonical_input_sha256": canonical_hashes,
        "instance_digest": INSTANCE_DIGEST,
        "accepted_fixture_sha256": FIXTURE_SHA256,
        "commands": [
            "python3 -m unittest discover -s outputs/qit_m1_gate_level -p 'test_*.py' -v",
            "python3 outputs/qit_m1_gate_level/run_validation.py",
        ],
        "network_or_provider_access": False,
        "new_dependencies_installed": False,
    }
    write_json(REPORTS / "environment.json", environment)

    sample_gamma, sample_beta = math.pi / 4, math.pi / (2 * math.sqrt(2))
    resource_report = {
        "status": "measured_untranspiled_gate_level_circuits",
        "basis": list(BASIS),
        "gate_set": ["ry", "x", "cx", "p", "h", "rz", "measure"],
        "sample_parameters": {"gamma": sample_gamma, "beta": sample_beta},
        "segments": {
            "preparation": resources(preparation_circuit(), "preparation"),
            "phase": resources(phase_circuit(sample_gamma), "phase"),
            "mixer": resources(mixer_circuit(sample_beta), "mixer"),
            "full_p1_with_measurement": resources(full_circuit(sample_gamma, sample_beta, True), "full_p1"),
        },
        "untranspiled_counts_parameter_invariant": True,
        "statevector_validation_parameter_pairs": len(pairs),
        "optimizer_circuit_evaluations": None,
        "optimizer_circuit_evaluations_missing_reason": "not_applicable_no_optimizer_or_benchmark_run",
        "shots_requested": None,
        "shots_completed": None,
        "shots_missing_reason": "not_applicable_statevector_validation",
        "transpiled_target_resources": None,
        "transpiled_target_missing_reason": "not_applicable_no_target_backend_or_transpilation",
        "physical_qubits": None,
        "routing": None,
        "queue_time_s": None,
        "qpu_execution_time_s": None,
        "monetary_cost": None,
        "hardware_fields_missing_reason": "not_measured_no_hardware_backend",
        "depth_definition": "Qiskit circuit.depth(): dependency layers on qubit/classical wires; unitary depth removes final measurements",
        "evidence_class": "IDEAL_STATEVECTOR_validation_resources_only",
    }
    write_json(REPORTS / "resource_report.json", resource_report)

    common_artifact = {
        "run_id": "m1-gate-level-ideal-2026-10-05-v1",
        "evidence_class": "IDEAL_STATEVECTOR",
        "instance_digest": INSTANCE_DIGEST,
        "accepted_spec_sha256": SPEC_SHA256,
        "recorded_at_utc": now,
        "status": "completed" if rec.fail_count == 0 else "failed",
        "configuration": {"p": 1, "parameter_order": ["gamma", "beta"],
                          "grid_pairs": 25, "deterministic_extra_pairs": 20,
                          "encoding": "m1-two-bit-direct/1.0.0",
                          "validator": "one_item_validator_v1"},
        "validator_lookup": {
            bitstring: {
                "hard_feasible": decode_and_validate(bitstring).hard_feasible,
                "objective_diagnostic": decode_and_validate(bitstring).objective_diagnostic,
                "accept_improvement_vs_10": decode_and_validate(bitstring).accept_improvement,
            } for bitstring in BASIS
        },
    }
    abstract_artifact = {**common_artifact, "method": "independent_scipy_matrix_exponential",
                         "source_sha256": source_hashes["abstract_reference.py"],
                         "cases": abstract_cases}
    gate_artifact = {**common_artifact, "method": "qiskit_primitive_gate_circuit_statevector",
                     "source_sha256": source_hashes["gate_circuits.py"],
                     "cases": gate_cases}
    write_json(REPORTS / "abstract_statevectors.json", abstract_artifact)
    write_json(REPORTS / "gate_statevectors.json", gate_artifact)

    report = {
        "run_id": common_artifact["run_id"],
        "recorded_at_utc": now,
        "status": "PASS" if rec.fail_count == 0 else "FAIL",
        "recommendation": "ACCEPT" if rec.fail_count == 0 else "REWORK",
        "scope": "ideal noiseless gate-level implementation/validation only",
        "accepted_spec_sha256": SPEC_SHA256,
        "instance_digest": INSTANCE_DIGEST,
        "thresholds": THRESHOLDS,
        "pass_count": rec.pass_count,
        "fail_count": rec.fail_count,
        "check_counts_by_name": dict(rec.counts),
        "maxima": rec.maxima,
        "failures": rec.failures,
        "negative_fixtures_detected": negative,
        "full_parameter_cases": full_case_metrics,
        "resource_report_sha256": sha256_file(REPORTS / "resource_report.json"),
        "environment_sha256": sha256_file(REPORTS / "environment.json"),
        "abstract_artifact_sha256": sha256_file(REPORTS / "abstract_statevectors.json"),
        "gate_artifact_sha256": sha256_file(REPORTS / "gate_statevectors.json"),
        "unittest_log_sha256": sha256_file(REPORTS / "unittest.txt") if (REPORTS / "unittest.txt").exists() else None,
        "limitations": [
            "No real QPU, IBM Runtime, noise model, shot experiment or optimizer was run.",
            "No target backend or transpilation was selected; physical resources are unknown.",
            "Finite parameter tests do not replace the accepted analytic preservation proof.",
            "The full Benchmark protocol remains open; no quantum advantage claim is made.",
        ],
    }
    write_json(REPORTS / "validation_report.json", report)
    print(f"status={report['status']} pass={rec.pass_count} fail={rec.fail_count}")
    for name in ("d_prep", "d_op_mixer", "d_op_phase", "leakage", "d_state_full", "tv_full", "reference_self_check"):
        maximum = rec.maxima.get(name)
        if maximum:
            print(f"{name}={maximum['value']:.12g} limit={maximum['threshold']:.12g} at={maximum['context']}")
    return 0 if rec.fail_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
