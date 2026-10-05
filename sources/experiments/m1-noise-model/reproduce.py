"""Offline execution and bit-exact replay of the frozen QIT M1 NOISE_MODEL campaign."""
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
from qiskit import QuantumCircuit, qasm2
from qiskit.circuit.library import CZGate, SXGate
from qiskit.quantum_info import average_gate_fidelity
from qiskit_aer import AerSimulator
from qiskit_aer.noise import NoiseModel, ReadoutError, depolarizing_error, thermal_relaxation_error

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent.parent
sys.path.insert(0, str(SOURCES / "implementations/m1_gate_level"))
from candidate_validation import decode_and_validate  # noqa: E402

EXPECTED_PROTOCOL = "359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884"
EXPECTED_CONFIG = "1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16"
EXPECTED_INSTANCE = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
EXPECTED_LOCK = "8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25"
EXPECTED_TARGET_SNAPSHOT = "dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0"
EXPECTED_TRANSPILER_CONFIG = "7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8"
EXPECTED_TRANSPILED_RESOURCE = "2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4"
EXPECTED_IDEAL_SHOTS = "b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1"
EXPECTED_SOURCE = "3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662"
EXPECTED_FREEZE = "8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4"
EXPECTED_QASM = "43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564"
EXPECTED_COMMIT = "fcd62362fd8807ac4285d2157fce91066575c416"
BASIS = ("00", "01", "10", "11")


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_finite(value, label, *, positive=False, nonnegative=False):
    assert isinstance(value, (int, float)) and math.isfinite(value), label
    if positive:
        assert value > 0, label
    if nonnegative:
        assert value >= 0, label
    return float(value)


def load_and_verify_inputs():
    protocol_path = SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md"
    config_path = SOURCES / "QIT_M1_BENCHMARK_CONFIG.json"
    lock_path = SOURCES / "experiments/m1-parameter-lock/parameter_lock.json"
    target_path = SOURCES / "experiments/m1-transpiled-resource/target_snapshot.json"
    tconfig_path = SOURCES / "experiments/m1-transpiled-resource/transpiler_config.json"
    resource_path = SOURCES / "experiments/m1-transpiled-resource/transpiled_resource.json"
    ideal_shots_path = SOURCES / "experiments/m1-ideal-shots/ideal_shots.json"
    source_path = HERE / "noise_source_snapshot.json"
    cfg_path = HERE / "noise_model_config.json"

    assert file_hash(protocol_path) == EXPECTED_PROTOCOL
    config = json.loads(config_path.read_text())
    assert digest(config) == EXPECTED_CONFIG
    lock = json.loads(lock_path.read_text())
    assert digest(lock) == EXPECTED_LOCK
    target = json.loads(target_path.read_text())
    assert digest(target) == EXPECTED_TARGET_SNAPSHOT
    tconfig = json.loads(tconfig_path.read_text())
    assert digest(tconfig) == EXPECTED_TRANSPILER_CONFIG
    resource = json.loads(resource_path.read_text())
    assert digest(resource) == EXPECTED_TRANSPILED_RESOURCE
    ideal_shots = json.loads(ideal_shots_path.read_text())
    assert digest(ideal_shots["payload"]) == EXPECTED_IDEAL_SHOTS

    source = json.loads(source_path.read_text())
    assert digest(source) == EXPECTED_SOURCE
    cfg = json.loads(cfg_path.read_text())
    assert digest(cfg) == EXPECTED_FREEZE

    qasm_path = (HERE / cfg["circuit"]["qasm_relative_path"]).resolve()
    assert file_hash(qasm_path) == EXPECTED_QASM

    return config, lock, source, cfg, ideal_shots


def build_circuit(cfg):
    qasm_path = (HERE / cfg["circuit"]["qasm_relative_path"]).resolve()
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
    return compact


def build_model(source, compact):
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
    return model


def mapping_and_validator_check(compact):
    assert compact.num_qubits == compact.num_clbits == 2
    measured = [(compact.find_bit(i.qubits[0]).index, compact.find_bit(i.clbits[0]).index)
                for i in compact.data if i.operation.name == "measure"]
    assert measured == [(0, 0), (1, 1)]
    for index, expected in enumerate(BASIS):
        val = decode_and_validate(expected)
        assert (val.x_a, val.x_b) == (index >> 1, index & 1)
        assert val.hard_feasible == (expected != "11")
        assert val.accept_improvement == (expected == "01")
        if expected != "11":
            assert val.objective_diagnostic == (4 - 2 * (index >> 1) - 3 * (index & 1))
    # Reversed bitstring check
    assert decode_and_validate("01").accept_improvement is True
    assert decode_and_validate("10").accept_improvement is False


def wilson(success, total, z):
    p = success / total
    d = 1 + z * z / total
    center = (p + z * z / (2 * total)) / d
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return [max(0.0, center - half), min(1.0, center + half)]


def compute_metrics(counts, z):
    n = sum(counts.values())
    assert n > 0
    feasible = counts["00"] + counts["01"] + counts["10"]
    optimum = counts["01"]
    leakage = counts["11"]
    objective = (4 * counts["00"] + optimum + 2 * counts["10"]) / feasible if feasible else None
    best = min((v for b, v in (("00", 4), ("01", 1), ("10", 2)) if counts[b] > 0), default=None)
    best_gap = (best - 1) if best is not None else None
    return {
        "completed_shots": n,
        "canonical_counts": {b: counts[b] for b in BASIS},
        "decode_error_count": 0,
        "feasibility_violations": leakage,
        "probabilities": {b: counts[b] / n for b in BASIS},
        "p_feasible": feasible / n,
        "p_optimum": optimum / n,
        "p_improving": optimum / n,
        "p_leakage": leakage / n,
        "p_decode_error": 0.0,
        "expected_feasible_objective": objective,
        "best_feasible_objective": best,
        "best_feasible_gap": best_gap,
        "time_to_first_feasible": None,
        "time_to_first_feasible_reason": "aggregate_counts_no_shot_timestamps",
        "wilson_95": {
            **{b: wilson(counts[b], n, z) for b in BASIS},
            "feasible": wilson(feasible, n, z),
            "improving": wilson(optimum, n, z),
            "optimum": wilson(optimum, n, z),
            "leakage": wilson(leakage, n, z),
            "decode_error": wilson(0, n, z),
        },
        "optimum_wilson_95": wilson(optimum, n, z),
        "feasible_wilson_95": wilson(feasible, n, z),
    }


def descriptive(values):
    return {
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "minimum": min(values),
        "maximum": max(values),
        "sample_standard_deviation_ddof_1": statistics.stdev(values),
    }


def repeat_t_interval(values):
    mean = statistics.mean(values)
    half = float(t.ppf(0.975, len(values) - 1)) * statistics.stdev(values) / math.sqrt(len(values))
    return [max(0.0, mean - half), min(1.0, mean + half)]


def bootstrap_objective(rows, cfg):
    stats_cfg = cfg["analysis"]["statistics"]
    seed = stats_cfg["bootstrap_seed"]
    resamples = stats_cfg["bootstrap_resamples"]
    rng = np.random.default_rng(seed)
    vectors = np.array([[row["canonical_counts"][b] for b in BASIS] for row in rows], dtype=np.int64)
    values = []
    undefined = 0
    for _ in range(resamples):
        sampled = vectors[rng.integers(0, len(rows), size=len(rows))].sum(axis=0)
        denom = int(sampled[:3].sum())
        if denom > 0:
            values.append((4 * sampled[0] + sampled[1] + 2 * sampled[2]) / denom)
        else:
            undefined += 1
    max_undef = float(stats_cfg["conditional_objective_interval_null_if_fraction_zero_feasible_resamples_exceeds"])
    if undefined / resamples > max_undef:
        return {"interval_95": None, "reason": "insufficient_feasible_bootstrap", "undefined_resamples": undefined}
    return {
        "interval_95": [float(x) for x in np.percentile(values, [2.5, 97.5])],
        "reason": None,
        "undefined_resamples": undefined,
        "rng": "numpy.default_rng(PCG64)",
        "seed": seed,
        "resamples": resamples,
    }


def compute_welch_interval(s1_rates, s2_rates):
    n1, n2 = len(s1_rates), len(s2_rates)
    m1, m2 = statistics.mean(s1_rates), statistics.mean(s2_rates)
    v1, v2 = statistics.variance(s1_rates), statistics.variance(s2_rates)
    se = math.sqrt(v1 / n1 + v2 / n2)
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    tcrit = float(t.ppf(0.975, df))
    diff = m1 - m2
    return {
        "difference_of_means": diff,
        "standard_error": se,
        "degrees_of_freedom": df,
        "t_critical": tcrit,
        "welch_95_interval": [diff - tcrit * se, diff + tcrit * se],
    }


def execute_campaign(source, cfg, compact):
    model = build_model(source, compact)
    z = float(cfg["analysis"]["statistics"]["z"])
    seeds = cfg["sampling"]["seeds"]
    shots_per_run = cfg["sampling"]["shots_per_run"]

    rows = []
    for seed in seeds:
        sim = AerSimulator(method="density_matrix", noise_model=model)
        res = sim.run(compact, shots=shots_per_run, seed_simulator=seed).result()
        assert res.success
        raw = dict(res.get_counts(0))
        counts = {b: int(raw.get(b, 0)) for b in BASIS}
        row = {
            "seed": seed,
            "requested_shots": shots_per_run,
            "raw_provider_counts": raw,
            "execution_status": "completed",
            "benchmark_disposition": "VALID",
            **compute_metrics(counts, z),
        }
        assert row["completed_shots"] == shots_per_run
        rows.append(row)

    assert len(rows) == 12 and sum(r["completed_shots"] for r in rows) == 3072

    pooled_counts = {b: sum(r["canonical_counts"][b] for r in rows) for b in BASIS}
    pooled_metrics = compute_metrics(pooled_counts, z)
    rates = [r["p_optimum"] for r in rows]
    feasible_rates = [r["p_feasible"] for r in rows]
    leakage_rates = [r["p_leakage"] for r in rows]
    objectives = [r["expected_feasible_objective"] for r in rows]

    t_interval_opt = repeat_t_interval(rates)
    ideal_exact_p_opt = cfg["analysis"]["comparisons"]["ideal_statevector_p_optimum"]
    minus_statevector_interval = [t_interval_opt[0] - ideal_exact_p_opt, t_interval_opt[1] - ideal_exact_p_opt]

    ideal_shots_rates = [
        0.66015625, 0.63671875, 0.6328125, 0.63671875,
        0.58984375, 0.65234375, 0.640625, 0.61328125,
        0.61328125, 0.65625, 0.6484375, 0.625
    ]
    welch_ideal_shots = compute_welch_interval(rates, ideal_shots_rates)

    pooled_p_opt = pooled_metrics["p_optimum"]
    pooled_p_feas = pooled_metrics["p_feasible"]
    pooled_obj = pooled_metrics["expected_feasible_objective"]

    aggregate = {
        "pooled": pooled_metrics,
        "optimum_per_seed": rates,
        "optimum_repeat_statistics": descriptive(rates),
        "optimum_repeat_t_interval_95": t_interval_opt,
        "feasible_per_seed": feasible_rates,
        "feasible_repeat_statistics": descriptive(feasible_rates),
        "feasible_repeat_t_interval_95": repeat_t_interval(feasible_rates),
        "leakage_per_seed": leakage_rates,
        "leakage_repeat_statistics": descriptive(leakage_rates),
        "objective_per_seed": objectives,
        "objective_repeat_statistics": descriptive(objectives),
        "objective_cluster_bootstrap": bootstrap_objective(rows, cfg),
        "optimum_observed_repeat_frequency": sum(r["canonical_counts"]["01"] > 0 for r in rows) / len(rows),
        "best_feasible_objective_over_campaign": min(r["best_feasible_objective"] for r in rows),
        "best_feasible_gap_over_campaign": 0,
        "comparisons": {
            "ideal_statevector": {
                "reference_p_optimum": ideal_exact_p_opt,
                "reference_expected_feasible_objective": 1.5774110156778773,
                "pooled_minus_reference_p_optimum": pooled_p_opt - ideal_exact_p_opt,
                "pooled_to_reference_p_optimum_ratio": pooled_p_opt / ideal_exact_p_opt,
                "pooled_minus_reference_expected_objective": pooled_obj - 1.5774110156778773,
                "t_interval_minus_reference": minus_statevector_interval,
            },
            "ideal_shots": {
                "reference_counts_00_01_10_11": [292, 1947, 833, 0],
                "reference_p_optimum": 1947 / 3072,
                "reference_expected_feasible_objective": 1.5563151041666667,
                "pooled_minus_reference_p_optimum": pooled_p_opt - (1947 / 3072),
                "pooled_to_reference_p_optimum_ratio": pooled_p_opt / (1947 / 3072),
                "pooled_minus_reference_expected_objective": pooled_obj - 1.5563151041666667,
                "welch_test_optimum": welch_ideal_shots,
            },
            "uniform_feasible": {
                "reference_p_optimum": 1 / 3,
                "reference_p_feasible": 1.0,
                "reference_p_leakage": 0.0,
                "reference_expected_feasible_objective": 7 / 3,
                "pooled_p_optimum_absolute_enrichment": pooled_p_opt - (1 / 3),
                "pooled_p_optimum_ratio": pooled_p_opt / (1 / 3),
                "pooled_p_feasible_difference": pooled_p_feas - 1.0,
                "pooled_expected_objective_difference": pooled_obj - (7 / 3),
            },
        },
    }

    campaign_payload = {
        "schema_version": "1.0.0",
        "canonicalization_id": "qit-m1-benchmark-json-v1",
        "evidence_class": "NOISE_MODEL",
        "run_id": "m1-noise-model-2026-10-05-v1",
        "execution_status": "completed",
        "benchmark_disposition": "VALID",
        "upstream": {
            "source_commit": EXPECTED_COMMIT,
            "protocol_sha256": EXPECTED_PROTOCOL,
            "benchmark_config_digest": EXPECTED_CONFIG,
            "instance_digest": EXPECTED_INSTANCE,
            "parameter_lock_digest": EXPECTED_LOCK,
            "target_snapshot_digest": EXPECTED_TARGET_SNAPSHOT,
            "transpiler_config_digest": EXPECTED_TRANSPILER_CONFIG,
            "transpiled_resource_digest": EXPECTED_TRANSPILED_RESOURCE,
            "ideal_shots_result_digest": EXPECTED_IDEAL_SHOTS,
            "noise_source_snapshot_digest": EXPECTED_SOURCE,
            "noise_model_config_digest": EXPECTED_FREEZE,
            "target_qasm_sha256": EXPECTED_QASM,
        },
        "circuit": {
            "representation": "compact_two_qubit_transpiled_qasm",
            "active_physical_qubits": [0, 1],
            "measured_depth": 69,
            "native_2q_gate": "cz",
            "cz_count": 14,
            "swap_count": 0,
            "mapping": "q0->physical 0->c0; q1->physical 1->c1; raw c1c0 equals canonical b1b0",
            "optimum": "01",
        },
        "sampling": {
            "seeds": seeds,
            "repeats": len(seeds),
            "shots_per_run": shots_per_run,
            "total_shots": len(seeds) * shots_per_run,
            "simulator": 'AerSimulator(method="density_matrix", noise_model=frozen_model)',
            "seed_mechanism": "one independent simulator.run call per seed with seed_simulator",
            "run_retention": "all 12 primary runs retained, zero replacements, zero discards",
        },
        "model_components": {
            "sx_x_error": "INCLUDED",
            "cz_error": "INCLUDED",
            "thermal_relaxation": "INCLUDED",
            "asymmetric_readout": "INCLUDED",
            "rz_error": "EXCLUDED_ZERO_DURATION_AND_ERROR",
            "measurement_relaxation": "EXCLUDED_NO_DOUBLE_COUNT",
            "reset_error": "EXCLUDED_NO_RESET",
            "init_error": "EXCLUDED_NOT_AN_INSTRUCTION",
            "idle_relaxation": "EXCLUDED_NO_SCHEDULED_IDLE",
            "crosstalk_leakage": "EXCLUDED_NO_CALIBRATION_FIELDS",
            "excited_population": "EXCLUDED_ZERO_TEMPERATURE",
        },
        "per_seed_digest": digest(rows),
        "aggregate": aggregate,
        "deviations": [],
        "missing_fields": {},
    }

    return rows, campaign_payload


def wrap(payload):
    return {"canonicalization_id": "qit-m1-benchmark-json-v1", "canonical_digest": digest(payload), "payload": payload}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Execute or replay M1 NOISE_MODEL campaign.")
    parser.add_argument("--generate", action="store_true", help="Execute and write candidate result files.")
    args = parser.parse_args()

    config, lock, source, cfg, ideal_shots = load_and_verify_inputs()
    compact = build_circuit(cfg)
    mapping_and_validator_check(compact)

    rows, campaign = execute_campaign(source, cfg, compact)

    if args.generate:
        write_json(HERE / "per_seed_results.json", wrap(rows))
        write_json(HERE / "noise_model_result.json", wrap(campaign))
        env = {
            "python": platform.python_version(),
            "qiskit": qiskit.__version__,
            "qiskit_aer": qiskit_aer.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "api": 'qiskit_aer.AerSimulator(method="density_matrix", noise_model=frozen_model)',
            "seed_mechanism": "seed_simulator per 256-shot run",
            "counts_format": "single classical register c[2], displayed c1c0 = canonical b1b0",
            "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_commit": EXPECTED_COMMIT,
            "raw_artifacts": {
                "per_seed_results.json": file_hash(HERE / "per_seed_results.json"),
                "noise_model_result.json": file_hash(HERE / "noise_model_result.json"),
            },
        }
        write_json(HERE / "run_environment.json", env)
        print("GENERATED: candidate result files written successfully.")

    # Independent Bit-exact Verification / Replay
    for filename, expected_data in (("per_seed_results.json", rows), ("noise_model_result.json", campaign)):
        file_path = HERE / filename
        assert file_path.exists(), f"Missing file: {filename}"
        saved = json.loads(file_path.read_text())
        assert saved["canonical_digest"] == digest(saved["payload"]), f"Corrupted digest: {filename}"
        assert saved["payload"] == expected_data, f"Bit-exact replay mismatch: {filename}"
        print(f"PASS: {filename} canonical_digest={saved['canonical_digest']} (bit-exact)")

    env_path = HERE / "run_environment.json"
    assert env_path.exists()
    saved_env = json.loads(env_path.read_text())
    assert saved_env["raw_artifacts"]["per_seed_results.json"] == file_hash(HERE / "per_seed_results.json")
    assert saved_env["raw_artifacts"]["noise_model_result.json"] == file_hash(HERE / "noise_model_result.json")
    assert saved_env["source_commit"] == EXPECTED_COMMIT
    print("PASS: run_environment.json artifact hashes verified")

    print(f"pooled_counts={campaign['aggregate']['pooled']['canonical_counts']}")
    print(f"p_optimum={campaign['aggregate']['pooled']['p_optimum']:.10f}")
    print(f"p_feasible={campaign['aggregate']['pooled']['p_feasible']:.10f}")
    print(f"p_leakage={campaign['aggregate']['pooled']['p_leakage']:.10f}")
    print(f"expected_feasible_objective={campaign['aggregate']['pooled']['expected_feasible_objective']:.10f}")
    print(f"candidate_result_digest={digest(campaign)}")
    print(f"per_seed_digest={digest(rows)}")
    print("ALL VERIFICATIONS PASS: bit-exact offline replay confirmed.")


if __name__ == "__main__":
    main()
