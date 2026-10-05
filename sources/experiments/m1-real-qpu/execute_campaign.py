"""Execution harness for QIT M1 REAL_QPU Primary Hardware Campaign."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import qiskit
from qiskit import qasm2
from qiskit.circuit.library import CZGate, SXGate
from qiskit.primitives.containers import SamplerPub
import qiskit_ibm_runtime
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
from qiskit_ibm_runtime.sampler import validate_classical_registers
import qiskit_ibm_runtime.base_primitive as bp

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent.parent
sys.path.insert(0, str(SOURCES / "implementations/m1_gate_level"))
from candidate_validation import decode_and_validate  # noqa: E402
from gate_circuits import counts_key_to_canonical  # noqa: E402

EXPECTED_CANONICAL_HEAD = "0b2313636eeb0654be969aad6945223944bb7041"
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

NUM_JOBS = 12
SHOTS_PER_JOB = 256
TOTAL_SHOTS = 3072


def canonical_digest(obj: object) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def make_json_serializable(obj):
    if isinstance(obj, (int, float, str, bool)) or obj is None:
        return obj
    elif isinstance(obj, (list, tuple)):
        return [make_json_serializable(x) for x in obj]
    elif isinstance(obj, dict):
        return {str(k): make_json_serializable(v) for k, v in obj.items()}
    elif hasattr(obj, "isoformat"):
        return obj.isoformat()
    elif hasattr(obj, "tolist"):
        return obj.tolist()
    else:
        return str(obj)


def check_canonical_start():
    print("--- 1. Canonical Start & Bindings Check ---")
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=SOURCES, capture_output=True, text=True, check=True)
    head = res.stdout.strip()
    if head != EXPECTED_CANONICAL_HEAD:
        print(f"BLOCKED_CANONICAL_START_MISMATCH: HEAD is {head}, expected {EXPECTED_CANONICAL_HEAD}")
        sys.exit(1)
    print(f"PASS: Canonical HEAD verified: {head}")

    # Check upstream bindings
    assert file_sha256(SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md") == EXPECTED_PROTOCOL
    assert canonical_digest(load_json(SOURCES / "QIT_M1_BENCHMARK_CONFIG.json")) == EXPECTED_CONFIG
    assert canonical_digest(load_json(SOURCES / "experiments/m1-parameter-lock/parameter_lock.json")) == EXPECTED_LOCK
    assert canonical_digest(load_json(SOURCES / "experiments/m1-transpiled-resource/transpiled_resource.json")) == EXPECTED_TRANSPILED_RESOURCE
    assert file_sha256(SOURCES / "experiments/m1-transpiled-resource/transpiled_circuit.qasm") == EXPECTED_QASM
    assert canonical_digest(load_json(SOURCES / "experiments/m1-ideal-shots/ideal_shots.json")["payload"]) == EXPECTED_IDEAL_SHOTS
    assert canonical_digest(load_json(SOURCES / "experiments/m1-noise-model/noise_model_config.json")) == EXPECTED_NOISE_FREEZE
    assert canonical_digest(load_json(SOURCES / "experiments/m1-noise-model/noise_model_result.json")["payload"]) == EXPECTED_NOISE_RESULT
    assert canonical_digest(load_json(HERE / "backend_readiness_snapshot.json")) == EXPECTED_BACKEND_SNAPSHOT
    assert canonical_digest(load_json(HERE / "real_qpu_execution_config.json")) == EXPECTED_EXECUTION_CONFIG
    print("PASS: All upstream and freeze digests verified.")


def run_preflight(service: QiskitRuntimeService, circuit):
    print("--- 2. Final Live Preflight ---")
    preflight_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        backend = service.backend("ibm_fez")
    except Exception as e:
        print(f"BLOCKED_TARGET_UNAVAILABLE: Could not retrieve ibm_fez: {e}")
        sys.exit(1)

    status = backend.status()
    if not status.operational or status.status_msg != "active":
        print(f"BLOCKED_TARGET_UNAVAILABLE: ibm_fez status: operational={status.operational}, msg={status.status_msg}")
        sys.exit(1)

    usage = service.usage()
    if usage["usage_limit_reached"] or usage["usage_remaining_seconds"] <= 0:
        print(f"BLOCKED_ACCOUNT_OR_QUOTA: usage limit reached or zero remaining seconds: {usage}")
        sys.exit(1)

    # Live ISA validation & Faulty check
    try:
        coerced_pubs = [SamplerPub.coerce((circuit, None, SHOTS_PER_JOB))]
        validate_classical_registers(coerced_pubs)
        bp.validate_isa_circuits([pub.circuit for pub in coerced_pubs], backend.target)
        backend.check_faulty(circuit)
    except Exception as e:
        print(f"BLOCKED_LIVE_CIRCUIT_INCOMPATIBLE: Circuit validation failed on live backend: {e}")
        sys.exit(1)

    preflight_info = {
        "timestamp_utc": preflight_time,
        "backend_name": backend.name,
        "backend_version": backend.backend_version,
        "status_msg": status.status_msg,
        "operational": status.operational,
        "pending_jobs": status.pending_jobs,
        "usage_limit_reached": usage["usage_limit_reached"],
        "usage_remaining_seconds": usage["usage_remaining_seconds"],
        "usage_limit_seconds": usage["usage_limit_seconds"],
        "isa_check": "PASS",
        "faulty_check": "PASS"
    }
    print(f"PASS: Live preflight completed successfully: {preflight_info}")
    return backend, preflight_info


def main():
    check_canonical_start()

    raw_dir = HERE / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Load frozen circuit
    qasm_text = (SOURCES / "experiments/m1-transpiled-resource/transpiled_circuit.qasm").read_text()
    circuit = qasm2.loads(qasm_text, custom_instructions=[
        qasm2.CustomInstruction("sx", 0, 1, SXGate, builtin=True),
        qasm2.CustomInstruction("cz", 0, 2, CZGate, builtin=True)
    ])

    service = QiskitRuntimeService()
    backend, preflight_info = run_preflight(service, circuit)

    (raw_dir / "preflight.json").write_text(json.dumps(preflight_info, indent=2), encoding="utf-8")

    print("\n--- 3. Authorized REAL_QPU Campaign Execution ---")
    print(f"Target backend: {backend.name}")
    print(f"Jobs to submit: {NUM_JOBS} independent jobs, {SHOTS_PER_JOB} shots/job = {TOTAL_SHOTS} total shots")

    submissions = []
    submissions_file = raw_dir / "submissions.json"
    if submissions_file.exists():
        submissions = json.loads(submissions_file.read_text(encoding="utf-8"))

    # We will track jobs by run_number 1..12
    completed_runs = {s["run_number"]: s for s in submissions if s.get("status") == "DONE"}

    active_job_handles = {}

    for run_number in range(1, NUM_JOBS + 1):
        if run_number in completed_runs:
            print(f"Run {run_number} already completed in previous attempt.")
            continue

        print(f"\nSubmitting primary job {run_number}/{NUM_JOBS}...")
        sampler = SamplerV2(mode=backend)
        sampler.options.twirling.enable_gates = False
        sampler.options.twirling.enable_measure = False
        sampler.options.dynamical_decoupling.enable = False

        sub_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
        job = sampler.run([(circuit, None, SHOTS_PER_JOB)])
        job_id = job.job_id()

        sub_record = {
            "run_number": run_number,
            "job_id": job_id,
            "backend": backend.name,
            "submission_timestamp_utc": sub_time,
            "requested_shots": SHOTS_PER_JOB,
            "circuit_sha256": EXPECTED_QASM,
            "mapping": {"q0": "phys_0->c0", "q1": "phys_1->c1"},
            "execution_options": {
                "twirling_gates": False,
                "twirling_measure": False,
                "dynamical_decoupling": False,
                "error_mitigation": None,
                "resilience": None
            },
            "status": "SUBMITTED",
            "retry_of": None
        }
        submissions.append(sub_record)
        submissions_file.write_text(json.dumps(submissions, indent=2), encoding="utf-8")
        active_job_handles[run_number] = (job, sub_record)
        print(f"   Submitted job {run_number}: ID = {job_id} at {sub_time}")

    print("\n--- 4. Tracking and Collecting Results ---")
    job_results_data = []

    for run_number in range(1, NUM_JOBS + 1):
        job_handle, sub_record = active_job_handles[run_number]
        job_id = sub_record["job_id"]
        print(f"Awaiting completion of run {run_number} (Job ID: {job_id})...")

        attempt = 1
        max_attempts = 3
        current_job = job_handle
        current_job_id = job_id
        current_sub_record = sub_record

        while True:
            try:
                # Wait for final state
                current_job.wait_for_final_state()
                status = current_job.status()
                print(f"   Run {run_number} final status: {status}")

                if status == "DONE":
                    result = current_job.result()
                    pub_res = result[0]
                    raw_counts = pub_res.data.c.get_counts()
                    completed_shots = sum(raw_counts.values())

                    if completed_shots != SHOTS_PER_JOB:
                        print(f"   WARNING: Partial shots ({completed_shots}/{SHOTS_PER_JOB}). Quarantine and retry.")
                        current_sub_record["status"] = "PARTIAL_INVALID"
                        current_sub_record["completed_shots"] = completed_shots
                        submissions_file.write_text(json.dumps(submissions, indent=2), encoding="utf-8")
                        raise RuntimeError(f"Partial shot count: {completed_shots}")

                    # Successful 256-shot job
                    current_sub_record["status"] = "DONE"
                    current_sub_record["completion_timestamp_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    current_sub_record["completed_shots"] = completed_shots
                    submissions_file.write_text(json.dumps(submissions, indent=2), encoding="utf-8")

                    # Extract job properties and metrics safely
                    metrics_data = make_json_serializable(current_job.metrics())
                    usage_data = make_json_serializable(current_job.usage())

                    raw_job_payload = {
                        "run_number": run_number,
                        "job_id": current_job_id,
                        "backend_name": backend.name,
                        "backend_version": backend.backend_version,
                        "submission_timestamp_utc": current_sub_record["submission_timestamp_utc"],
                        "completion_timestamp_utc": current_sub_record["completion_timestamp_utc"],
                        "requested_shots": SHOTS_PER_JOB,
                        "completed_shots": completed_shots,
                        "raw_counts": raw_counts,
                        "metadata": make_json_serializable(pub_res.metadata),
                        "metrics": metrics_data,
                        "usage": usage_data,
                        "retry_of": current_sub_record["retry_of"]
                    }
                    raw_job_file = raw_dir / f"job_{run_number:02d}_{current_job_id}.json"
                    raw_job_file.write_text(json.dumps(raw_job_payload, indent=2), encoding="utf-8")
                    job_results_data.append(raw_job_payload)
                    print(f"   PASS: Run {run_number} completed. Counts: {raw_counts}")
                    break
                else:
                    # Technical failure
                    err_msg = current_job.error_message()
                    print(f"   Technical failure on run {run_number}: {status} - {err_msg}")
                    current_sub_record["status"] = str(status)
                    current_sub_record["error_message"] = err_msg
                    submissions_file.write_text(json.dumps(submissions, indent=2), encoding="utf-8")
                    raise RuntimeError(f"Technical job failure: {status}")

            except Exception as e:
                attempt += 1
                if attempt > max_attempts:
                    print(f"FATAL: Max retries exceeded for run {run_number}: {e}")
                    sys.exit(1)

                failed_id = current_job_id
                print(f"Initiating technical retry {attempt}/{max_attempts} for run {run_number} (failed job: {failed_id})...")
                sampler = SamplerV2(mode=backend)
                sampler.options.twirling.enable_gates = False
                sampler.options.twirling.enable_measure = False
                sampler.options.dynamical_decoupling.enable = False

                retry_sub_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
                new_job = sampler.run([(circuit, None, SHOTS_PER_JOB)])
                new_job_id = new_job.job_id()

                new_sub_record = {
                    "run_number": run_number,
                    "job_id": new_job_id,
                    "backend": backend.name,
                    "submission_timestamp_utc": retry_sub_time,
                    "requested_shots": SHOTS_PER_JOB,
                    "circuit_sha256": EXPECTED_QASM,
                    "mapping": {"q0": "phys_0->c0", "q1": "phys_1->c1"},
                    "execution_options": {
                        "twirling_gates": False,
                        "twirling_measure": False,
                        "dynamical_decoupling": False,
                        "error_mitigation": None,
                        "resilience": None
                    },
                    "status": "SUBMITTED",
                    "retry_of": failed_id
                }
                submissions.append(new_sub_record)
                submissions_file.write_text(json.dumps(submissions, indent=2), encoding="utf-8")
                current_job = new_job
                current_job_id = new_job_id
                current_sub_record = new_sub_record
                time.sleep(2)

    # Save manifest
    manifest_data = {
        "canonical_source_head": EXPECTED_CANONICAL_HEAD,
        "backend": backend.name,
        "backend_version": backend.backend_version,
        "circuit_sha256": EXPECTED_QASM,
        "execution_freeze_digest": EXPECTED_EXECUTION_CONFIG,
        "total_jobs": len(job_results_data),
        "total_shots_completed": sum(j["completed_shots"] for j in job_results_data),
        "recorded_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "jobs": [
            {
                "run_number": j["run_number"],
                "job_id": j["job_id"],
                "requested_shots": j["requested_shots"],
                "completed_shots": j["completed_shots"],
                "raw_counts": j["raw_counts"],
                "submission_timestamp_utc": j["submission_timestamp_utc"],
                "completion_timestamp_utc": j["completion_timestamp_utc"],
                "retry_of": j["retry_of"]
            }
            for j in job_results_data
        ]
    }
    manifest_file = raw_dir / "manifest.json"
    manifest_file.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
    manifest_digest = canonical_digest(manifest_data)
    print(f"\nALL 12 PRIMARY JOBS COMPLETED SUCCESSFULLY.")
    print(f"Total hardware shots completed: {manifest_data['total_shots_completed']}")
    print(f"Manifest canonical digest: {manifest_digest}")


if __name__ == "__main__":
    main()
