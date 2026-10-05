"""Offline, exact replay of the frozen QIT M1 IDEAL_SHOTS campaign."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import t
import qiskit
import qiskit_aer
from qiskit import qasm3
from qiskit.quantum_info import Statevector
from qiskit.result import Counts
from qiskit_aer import AerSimulator

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parents[1]
sys.path.insert(0, str(SOURCES / "implementations/m1_gate_level"))
from gate_circuits import full_circuit, counts_key_to_canonical  # noqa: E402
from candidate_validation import decode_and_validate  # noqa: E402

EXPECTED_CONFIG = "1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16"
EXPECTED_LOCK = "8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25"
EXPECTED_PROTOCOL = "359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884"
EXPECTED_CIRCUIT = "139e79d04a8bb05083c0cec86852252198935beee0f372c8dd5bce3539161514"
EXPECTED_INSTANCE = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
BASIS = ("00", "01", "10", "11")


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inputs():
    config_path = SOURCES / "QIT_M1_BENCHMARK_CONFIG.json"
    lock_path = SOURCES / "experiments/m1-parameter-lock/parameter_lock.json"
    protocol_path = SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md"
    circuit_path = SOURCES / "implementations/m1_gate_level/gate_circuits.py"
    config = json.loads(config_path.read_text())
    lock = json.loads(lock_path.read_text())
    assert digest(config) == EXPECTED_CONFIG
    assert digest(lock) == EXPECTED_LOCK
    assert file_hash(protocol_path) == EXPECTED_PROTOCOL
    assert file_hash(circuit_path) == EXPECTED_CIRCUIT
    assert config["instance_digest"] == EXPECTED_INSTANCE
    assert lock["provenance"]["config_canonical_digest"] == EXPECTED_CONFIG
    assert lock["provenance"]["instance_digest"] == EXPECTED_INSTANCE
    point = lock["selected_parameter_point"]
    assert point == {
        "beta_radians": math.pi / (4 * math.sqrt(2)),
        "beta_symbolic": "pi/(4*sqrt(2))",
        "gamma_radians": math.pi / 2,
        "gamma_symbolic": "pi/2",
        "grid_index": 11,
        "grid_indices": {"beta_index": 1, "gamma_index": 2},
    }
    expected_probs = (0.0976310729378176, 0.6178511301977578, 0.2845177968644246, 0.0)
    assert all(abs(lock["selection_metrics"]["p_" + b] - p) < 1e-15 for b, p in zip(BASIS, expected_probs))
    assert lock["selection_metrics"]["p_feasible"] == 1.0
    assert lock["selection_metrics"]["p_optimum"] == expected_probs[1]
    sampling = config["sampling"]
    assert sampling["ideal_simulator_seeds"] == list(range(2026100501, 2026100513))
    assert (sampling["repeats"], sampling["shots_per_repeat"], sampling["shots_per_evidence_class"]) == (12, 256, 3072)
    assert config["basis"] == list(BASIS)
    assert config["bit_order"] == "b_1b_0"
    assert config["feasible"] == ["00", "01", "10"]
    assert config["proven_optimum"] == {"bitstring": "01", "objective": 1}
    assert config["feasible_objectives"] == {"00": 4, "01": 1, "10": 2}
    return config, lock


def mapping_check(circuit):
    assert circuit.num_qubits == circuit.num_clbits == 2
    measured = [(circuit.find_bit(i.qubits[0]).index, circuit.find_bit(i.clbits[0]).index)
                for i in circuit.data if i.operation.name == "measure"]
    assert measured == [(0, 0), (1, 1)]
    # Qiskit's single two-bit classical register displays c1c0. Synthetic
    # hexadecimal results verify its formatter without consuming campaign shots.
    for index, expected in enumerate(BASIS):
        raw = next(iter(Counts({hex(index): 1}, creg_sizes=[["c", 2]], memory_slots=2)))
        assert raw == expected
        assert counts_key_to_canonical(raw, "c1c0") == expected
        assert (int(expected[0]), int(expected[1])) == (index >> 1, index & 1)
        validation = decode_and_validate(expected)
        assert (validation.x_a, validation.x_b) == (index >> 1, index & 1)
        assert validation.hard_feasible == (expected != "11")
        assert validation.objective_diagnostic == (4 - 2*(index >> 1) - 3*(index & 1))
        assert validation.accept_improvement == (expected == "01")
    assert counts_key_to_canonical("01") == "01"  # q0=1 -> x_B=1, optimum
    assert counts_key_to_canonical("01") != "10"  # explicit swap detector
    try:
        counts_key_to_canonical("01", "c0c1")
    except ValueError:
        pass
    else:
        raise AssertionError("reversed register manifest accepted")


def wilson(success, total, z):
    p = success / total
    d = 1 + z*z/total
    center = (p + z*z/(2*total))/d
    half = z*math.sqrt(p*(1-p)/total + z*z/(4*total*total))/d
    return [max(0.0, center-half), min(1.0, center+half)]


def metrics(counts, z):
    n = sum(counts.values())
    assert n > 0
    feasible = sum(counts[b] for b in ("00", "01", "10"))
    optimum = counts["01"]
    objective = (4*counts["00"] + optimum + 2*counts["10"])/feasible if feasible else None
    best = min((v for b, v in (("00", 4), ("01", 1), ("10", 2)) if counts[b]), default=None)
    return {
        "completed_shots": n, "canonical_counts": counts,
        "decode_error_count": 0, "feasibility_violations": counts["11"],
        "probabilities": {b: counts[b]/n for b in BASIS},
        "p_feasible": feasible/n, "p_optimum": optimum/n,
        "p_improving": optimum/n, "p_leakage": counts["11"]/n,
        "p_decode_error": 0.0,
        "expected_feasible_objective": objective,
        "best_feasible_objective": best,
        "time_to_first_feasible": None,
        "time_to_first_feasible_reason": "aggregate_counts_no_shot_timestamps",
        "wilson_95": {**{b: wilson(counts[b], n, z) for b in BASIS},
                      "feasible": wilson(feasible, n, z),
                      "improving": wilson(optimum, n, z),
                      "optimum": wilson(optimum, n, z),
                      "leakage": wilson(counts["11"], n, z),
                      "decode_error": wilson(0, n, z)},
        "optimum_wilson_95": wilson(optimum, n, z),
        "feasible_wilson_95": wilson(feasible, n, z),
    }


def descriptive(values):
    return {"mean": statistics.mean(values), "median": statistics.median(values),
            "minimum": min(values), "maximum": max(values),
            "sample_standard_deviation_ddof_1": statistics.stdev(values)}


def repeat_t_interval(values):
    mean = statistics.mean(values)
    half = float(t.ppf(.975, len(values)-1)) * statistics.stdev(values)/math.sqrt(len(values))
    return [max(0.0, mean-half), min(1.0, mean+half)]


def bootstrap_objective(rows, config):
    stats = config["statistics"]
    rng = np.random.default_rng(stats["bootstrap_seed"])
    vectors = np.array([[row["canonical_counts"][b] for b in BASIS] for row in rows], dtype=np.int64)
    values = []
    undefined = 0
    for _ in range(stats["bootstrap_resamples"]):
        sampled = vectors[rng.integers(0, len(rows), size=len(rows))].sum(axis=0)
        denominator = int(sampled[:3].sum())
        if denominator:
            values.append((4*sampled[0] + sampled[1] + 2*sampled[2])/denominator)
        else:
            undefined += 1
    if undefined/stats["bootstrap_resamples"] > float(stats["conditional_objective_interval_null_if_fraction_zero_feasible_resamples_exceeds"]):
        return {"interval_95": None, "reason": "insufficient_feasible_bootstrap", "undefined_resamples": undefined}
    return {"interval_95": [float(x) for x in np.percentile(values, [2.5, 97.5])],
            "reason": None, "undefined_resamples": undefined,
            "rng": "numpy.default_rng(PCG64)", "seed": stats["bootstrap_seed"],
            "resamples": stats["bootstrap_resamples"]}


def execute(config, lock):
    p = lock["selected_parameter_point"]
    circuit = full_circuit(p["gamma_radians"], p["beta_radians"], measure=True)
    circuit_digest = hashlib.sha256(qasm3.dumps(circuit).encode("utf-8")).hexdigest()
    mapping_check(circuit)
    ideal = Statevector.from_instruction(circuit.remove_final_measurements(inplace=False)).probabilities()
    assert all(abs(float(ideal[i])-lock["selection_metrics"]["p_"+b]) < 1e-12 for i, b in enumerate(BASIS))
    z = float(config["statistics"]["z"])
    rows = []
    for seed in config["sampling"]["ideal_simulator_seeds"]:
        # Separate simulator job and RNG seed for each frozen repeat.
        sim = AerSimulator(method="statevector", noise_model=None)
        result = sim.run(circuit, shots=config["sampling"]["shots_per_repeat"], seed_simulator=seed).result()
        assert result.success
        raw = dict(result.get_counts(0))
        canonical = dict.fromkeys(BASIS, 0)
        for key, count in raw.items():
            canonical[counts_key_to_canonical(key, "c1c0")] += int(count)
        row = {"seed": seed, "requested_shots": config["sampling"]["shots_per_repeat"],
               "measured_circuit_qasm3_sha256": circuit_digest,
               "raw_provider_counts": raw, "execution_status": "completed",
               "benchmark_disposition": "VALID", **metrics(canonical, z)}
        assert row["completed_shots"] == row["requested_shots"]
        rows.append(row)
    assert len(rows) == 12 and sum(r["completed_shots"] for r in rows) == 3072
    assert all(r["feasibility_violations"] == 0 for r in rows)
    pooled = {b: sum(r["canonical_counts"][b] for r in rows) for b in BASIS}
    rates = [r["p_optimum"] for r in rows]
    objectives = [r["expected_feasible_objective"] for r in rows]
    aggregate = {
        "pooled": metrics(pooled, z),
        "optimum_per_seed": rates, "optimum_repeat_statistics": descriptive(rates),
        "optimum_repeat_t_interval_95": repeat_t_interval(rates),
        "feasible_repeat_statistics": descriptive([r["p_feasible"] for r in rows]),
        "objective_per_seed": objectives, "objective_repeat_statistics": descriptive(objectives),
        "objective_cluster_bootstrap": bootstrap_objective(rows, config),
        "optimum_observed_repeat_frequency": sum(r["canonical_counts"]["01"] > 0 for r in rows)/len(rows),
        "best_feasible_objective_over_campaign": min(r["best_feasible_objective"] for r in rows),
        "ideal_reference_p_optimum": lock["selection_metrics"]["p_optimum"],
        "pooled_minus_ideal_p_optimum": pooled["01"]/3072-lock["selection_metrics"]["p_optimum"],
        "per_seed_minus_ideal_p_optimum": [x-lock["selection_metrics"]["p_optimum"] for x in rates],
        "uniform_feasible_baseline": {
            "p_feasible": 1.0, "p_optimum": 1/3, "p_improving": 1/3,
            "expected_feasible_objective": 7/3,
            "pooled_p_optimum_absolute_enrichment": pooled["01"]/3072-1/3,
            "pooled_p_optimum_ratio": (pooled["01"]/3072)/(1/3),
            "pooled_expected_objective_difference": (4*pooled["00"]+pooled["01"]+2*pooled["10"])/3072-7/3,
        },
    }
    return circuit_digest, ideal, rows, aggregate


def wrap(payload):
    return {"canonicalization_id": "qit-m1-benchmark-json-v1", "canonical_digest": digest(payload), "payload": payload}


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true", help="write candidate artifacts; default verifies existing artifacts")
    args = parser.parse_args()
    config, lock = load_inputs()
    circuit_digest, ideal, rows, aggregate = execute(config, lock)
    campaign = {
        "evidence_class": "IDEAL_SHOTS", "run_id": "m1-ideal-shots-2026-10-05-v1",
        "execution_status": "completed", "benchmark_disposition": "VALID",
        "protocol_id": config["protocol_id"], "protocol_config_digest": EXPECTED_CONFIG,
        "protocol_spec_sha256": EXPECTED_PROTOCOL, "parameter_lock_digest": EXPECTED_LOCK,
        "instance_digest": EXPECTED_INSTANCE, "encoding_id": config["encoding_id"],
        "validator_id": config["validator_id"], "evaluator_id": config["evaluator_id"],
        "gate_circuit_source_sha256": EXPECTED_CIRCUIT, "source_commit": "c4f06b07933b493e1d47459a8991e97cc5fb65a9",
        "measured_circuit_qasm3_sha256": circuit_digest,
        "parameter_point": lock["selected_parameter_point"],
        "shots_per_repeat": config["sampling"]["shots_per_repeat"],
        "seeds": config["sampling"]["ideal_simulator_seeds"],
        "simulator": "qiskit_aer.AerSimulator(method=statevector, noise_model=None)",
        "seed_mechanism": "one independent AerSimulator.run per seed with seed_simulator",
        "bit_mapping": "q0->c0->right character b0=x_B; q1->c1->left character b1=x_A; raw c1c0 key equals canonical b1b0",
        "ideal_circuit_probabilities": {b: float(ideal[i]) for i, b in enumerate(BASIS)},
        "per_seed_digest": digest(rows), "aggregate": aggregate,
        "deviations": [], "missing_fields": {},
    }
    if args.generate:
        write(HERE / "per_seed_results.json", wrap(rows))
        write(HERE / "ideal_shots.json", wrap(campaign))
        environment = {
            "python": platform.python_version(), "qiskit": qiskit.__version__,
            "qiskit_aer": qiskit_aer.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
            "api": "qiskit_aer.AerSimulator.run, Result.get_counts",
            "seed": "seed_simulator per 256-shot run", "counts": "single classical register c[2], displayed c1c0",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_commit": campaign["source_commit"],
            "raw_artifacts": {"per_seed_results.json": file_hash(HERE / "per_seed_results.json"),
                              "ideal_shots.json": file_hash(HERE / "ideal_shots.json")},
        }
        write(HERE / "environment.json", environment)
    for filename, expected in (("per_seed_results.json", rows), ("ideal_shots.json", campaign)):
        saved = json.loads((HERE / filename).read_text())
        assert saved["canonical_digest"] == digest(saved["payload"])
        assert saved["payload"] == expected, f"bit-exact reproduction failed: {filename}"
        print(filename, saved["canonical_digest"], "PASS, bit-exact")
    environment = json.loads((HERE / "environment.json").read_text())
    assert environment["raw_artifacts"] == {
        "per_seed_results.json": file_hash(HERE / "per_seed_results.json"),
        "ideal_shots.json": file_hash(HERE / "ideal_shots.json"),
    }
    assert (environment["python"], environment["qiskit"], environment["qiskit_aer"],
            environment["numpy"], environment["scipy"]) == (
                platform.python_version(), qiskit.__version__, qiskit_aer.__version__, np.__version__, scipy.__version__)
    print("input digests, measurement mapping, locked statevector, 12 seeds, 3072 counts, and aggregates: PASS")


if __name__ == "__main__":
    main()
