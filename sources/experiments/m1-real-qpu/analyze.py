"""Offline deterministic analysis and independent verification of QIT M1 REAL_QPU results."""
from __future__ import annotations

import hashlib
import json
import math
import platform
import sys
from pathlib import Path
import numpy as np
import qiskit
import qiskit_ibm_runtime

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent.parent
sys.path.insert(0, str(SOURCES / "implementations/m1_gate_level"))
from candidate_validation import decode_and_validate  # noqa: E402
from gate_circuits import counts_key_to_canonical  # noqa: E402

EXPECTED_CANONICAL_HEAD = "0b2313636eeb0654be969aad6945223944bb7041"
EXPECTED_EXECUTION_CONFIG = "f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2"
EXPECTED_QASM = "43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564"

Z_95 = 1.9599639845
T_95_DF11 = 2.200985160082949  # scipy.stats.t.ppf(0.975, 11)

IDEAL_STATEVECTOR = {
    "p_optimum": 0.6178511301977578,
    "p_feasible": 1.0,
    "p_leakage": 0.0,
    "expected_feasible_objective": 1.5774110360
}

IDEAL_SHOTS = {
    "p_optimum": 0.6337890625,
    "p_feasible": 1.0,
    "p_leakage": 0.0,
    "expected_feasible_objective": 1.5563151042,
    "counts": {"00": 292, "01": 1947, "10": 833, "11": 0}
}

NOISE_MODEL = {
    "p_optimum": 0.5250651042,
    "p_feasible": 0.9645182292,
    "p_leakage": 0.0354817708,
    "expected_feasible_objective": 1.7769152886,
    "counts": {"00": 476, "01": 1613, "10": 874, "11": 109}
}

UNIFORM_FEASIBLE = {
    "p_optimum": 1.0 / 3.0,
    "p_feasible": 1.0,
    "p_leakage": 0.0,
    "expected_feasible_objective": 7.0 / 3.0
}


def canonical_digest(obj: object) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def wilson_score_interval(successes: int, total: int, z: float = Z_95) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z**2) / total
    center = (p + (z**2) / (2 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) / total) + ((z**2) / (4 * (total**2))))) / denom
    return max(0.0, center - half), min(1.0, center + half)


def run_analysis():
    raw_dir = HERE / "raw"
    manifest_file = raw_dir / "manifest.json"
    if not manifest_file.exists():
        print("Manifest not found. Campaign execution has not finished.")
        return

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    jobs = manifest["jobs"]
    assert len(jobs) == 12, f"Expected 12 jobs, found {len(jobs)}"

    print("=== QIT M1 REAL_QPU Analysis & Independent Verification ===")
    print(f"Total jobs: {len(jobs)}")

    per_job_canonical = []
    pooled_counts = {"00": 0, "01": 0, "10": 0, "11": 0, "decode_errors": 0}

    for job in jobs:
        run_number = job["run_number"]
        job_id = job["job_id"]
        raw_counts = job["raw_counts"]
        completed_shots = job["completed_shots"]
        assert completed_shots == 256, f"Run {run_number} shots != 256"

        counts_canonical = {"00": 0, "01": 0, "10": 0, "11": 0, "decode_errors": 0}
        for raw_k, c in raw_counts.items():
            try:
                can_k = counts_key_to_canonical(raw_k, register_order="c1c0")
                if can_k in counts_canonical:
                    counts_canonical[can_k] += c
                else:
                    counts_canonical["decode_errors"] += c
            except Exception:
                counts_canonical["decode_errors"] += c

        # Validate bitstrings with independent validator
        for bitstring, count in counts_canonical.items():
            if bitstring in ("00", "01", "10", "11") and count > 0:
                val = decode_and_validate(bitstring)
                assert val.accept_improvement == (bitstring == "01")
                assert val.hard_feasible == (bitstring != "11")

        n_00 = counts_canonical["00"]
        n_01 = counts_canonical["01"]
        n_10 = counts_canonical["10"]
        n_11 = counts_canonical["11"]
        n_e = counts_canonical["decode_errors"]
        n_feas = n_00 + n_01 + n_10

        p_feas = n_feas / completed_shots
        p_opt = n_01 / completed_shots
        p_leak = n_11 / completed_shots
        p_err = n_e / completed_shots
        e_obj = (4 * n_00 + 1 * n_01 + 2 * n_10) / n_feas if n_feas > 0 else None

        job_summary = {
            "run_number": run_number,
            "job_id": job_id,
            "submission_timestamp_utc": job["submission_timestamp_utc"],
            "completion_timestamp_utc": job["completion_timestamp_utc"],
            "requested_shots": 256,
            "completed_shots": 256,
            "counts": counts_canonical,
            "p_feasible": p_feas,
            "p_optimum": p_opt,
            "p_improving": p_opt,
            "p_leakage": p_leak,
            "p_decode_error": p_err,
            "feasible_conditional_objective": e_obj
        }
        per_job_canonical.append(job_summary)

        for k, v in counts_canonical.items():
            pooled_counts[k] += v

    total_shots = sum(j["completed_shots"] for j in per_job_canonical)
    assert total_shots == 3072, f"Total shots != 3072: {total_shots}"

    n_00 = pooled_counts["00"]
    n_01 = pooled_counts["01"]
    n_10 = pooled_counts["10"]
    n_11 = pooled_counts["11"]
    n_e = pooled_counts["decode_errors"]
    n_feas = n_00 + n_01 + n_10

    p_feas = n_feas / total_shots
    p_opt = n_01 / total_shots
    p_leak = n_11 / total_shots
    p_err = n_e / total_shots
    e_obj = (4 * n_00 + 1 * n_01 + 2 * n_10) / n_feas if n_feas > 0 else None

    # Wilson intervals
    w_feas_low, w_feas_high = wilson_score_interval(n_feas, total_shots)
    w_opt_low, w_opt_high = wilson_score_interval(n_01, total_shots)
    w_leak_low, w_leak_high = wilson_score_interval(n_11, total_shots)

    # Run-level statistics
    p_opt_list = [j["p_optimum"] for j in per_job_canonical]
    mean_p_opt = float(np.mean(p_opt_list))
    std_p_opt = float(np.std(p_opt_list, ddof=1))
    median_p_opt = float(np.median(p_opt_list))
    min_p_opt = float(np.min(p_opt_list))
    max_p_opt = float(np.max(p_opt_list))

    t_half_opt = T_95_DF11 * std_p_opt / math.sqrt(12)
    t_opt_low = mean_p_opt - t_half_opt
    t_opt_high = mean_p_opt + t_half_opt

    # Cluster bootstrap for E[f|F]
    rng = np.random.default_rng(2026100701)
    bootstrap_resamples = 10000
    boot_objs = []
    matrix = np.array([[j["counts"]["00"], j["counts"]["01"], j["counts"]["10"]] for j in per_job_canonical])

    for _ in range(bootstrap_resamples):
        indices = rng.integers(0, 12, size=12)
        sample = matrix[indices].sum(axis=0)
        c00, c01, c10 = sample
        nf = c00 + c01 + c10
        if nf > 0:
            boot_objs.append((4 * c00 + 1 * c01 + 2 * c10) / nf)

    boot_low = float(np.percentile(boot_objs, 2.5))
    boot_high = float(np.percentile(boot_objs, 97.5))

    # Exploratory Signal
    signal_wilson_pass = w_opt_low > (1.0 / 3.0)
    signal_t_pass = t_opt_low > (1.0 / 3.0)
    exploratory_signal = "PASS" if (signal_wilson_pass and signal_t_pass) else "FAIL"

    # Comparisons
    comparisons = {
        "uniform_feasible": {
            "delta_p_optimum": p_opt - UNIFORM_FEASIBLE["p_optimum"],
            "delta_expected_feasible_objective": e_obj - UNIFORM_FEASIBLE["expected_feasible_objective"],
            "enrichment_ratio": p_opt / UNIFORM_FEASIBLE["p_optimum"]
        },
        "ideal_statevector": {
            "delta_p_optimum": p_opt - IDEAL_STATEVECTOR["p_optimum"],
            "delta_p_feasible": p_feas - IDEAL_STATEVECTOR["p_feasible"],
            "delta_expected_feasible_objective": e_obj - IDEAL_STATEVECTOR["expected_feasible_objective"],
            "retention_ratio": p_opt / IDEAL_STATEVECTOR["p_optimum"]
        },
        "ideal_shots": {
            "delta_p_optimum": p_opt - IDEAL_SHOTS["p_optimum"],
            "delta_p_feasible": p_feas - IDEAL_SHOTS["p_feasible"],
            "delta_expected_feasible_objective": e_obj - IDEAL_SHOTS["expected_feasible_objective"],
            "retention_ratio": p_opt / IDEAL_SHOTS["p_optimum"]
        },
        "noise_model": {
            "delta_p_optimum": p_opt - NOISE_MODEL["p_optimum"],
            "delta_p_feasible": p_feas - NOISE_MODEL["p_feasible"],
            "delta_p_leakage": p_leak - NOISE_MODEL["p_leakage"],
            "delta_expected_feasible_objective": e_obj - NOISE_MODEL["expected_feasible_objective"],
            "retention_ratio": p_opt / NOISE_MODEL["p_optimum"]
        }
    }

    pooled_result = {
        "benchmark_instance": "m1-reference-001",
        "canonical_source_head": EXPECTED_CANONICAL_HEAD,
        "execution_freeze_digest": EXPECTED_EXECUTION_CONFIG,
        "target_circuit_sha256": EXPECTED_QASM,
        "target_backend": manifest["backend"],
        "target_processor": "Heron r2",
        "total_jobs": 12,
        "shots_per_job": 256,
        "total_completed_shots": total_shots,
        "counts": pooled_counts,
        "rates": {
            "p_feasible": p_feas,
            "p_optimum": p_opt,
            "p_improving": p_opt,
            "p_leakage": p_leak,
            "p_decode_error": p_err
        },
        "objective": {
            "best_feasible_objective": 1,
            "best_feasible_gap": 0,
            "feasible_conditional_objective": e_obj
        },
        "uncertainty": {
            "wilson_95": {
                "p_feasible": [w_feas_low, w_feas_high],
                "p_optimum": [w_opt_low, w_opt_high],
                "p_leakage": [w_leak_low, w_leak_high]
            },
            "run_level_p_optimum": {
                "mean": mean_p_opt,
                "median": median_p_opt,
                "min": min_p_opt,
                "max": max_p_opt,
                "std": std_p_opt,
                "student_t_95": [t_opt_low, t_opt_high]
            },
            "cluster_bootstrap_feasible_conditional_objective_95": [boot_low, boot_high]
        },
        "exploratory_optimization_signal": {
            "definition": "pooled_wilson_lower_bound > 1/3 and run_level_t_lower_bound > 1/3",
            "wilson_lower_bound": w_opt_low,
            "student_t_lower_bound": t_opt_low,
            "result": exploratory_signal,
            "scientific_boundary": "Exploratory signal criterion only; not quantum advantage, speedup, or evidence validity threshold."
        },
        "comparisons": comparisons
    }

    # Save per_job_results.json
    per_job_file = HERE / "per_job_results.json"
    per_job_payload = {
        "canonical_source_head": EXPECTED_CANONICAL_HEAD,
        "execution_freeze_digest": EXPECTED_EXECUTION_CONFIG,
        "target_backend": manifest["backend"],
        "jobs": per_job_canonical
    }
    per_job_file.write_text(json.dumps(per_job_payload, indent=2), encoding="utf-8")
    per_job_digest = canonical_digest(per_job_payload)

    # Save real_qpu_result.json
    result_file = HERE / "real_qpu_result.json"
    result_file.write_text(json.dumps(pooled_result, indent=2), encoding="utf-8")
    result_digest = canonical_digest(pooled_result)

    # Save execution_environment.json
    env_file = HERE / "execution_environment.json"
    env_data = {
        "canonical_source_head": EXPECTED_CANONICAL_HEAD,
        "backend": manifest["backend"],
        "backend_version": manifest["backend_version"],
        "platform": platform.platform(),
        "python": sys.version,
        "qiskit": qiskit.__version__,
        "qiskit_ibm_runtime": qiskit_ibm_runtime.__version__,
        "numpy": np.__version__,
        "manifest_canonical_digest": canonical_digest(manifest),
        "per_job_payload_digest": per_job_digest,
        "result_payload_digest": result_digest
    }
    env_file.write_text(json.dumps(env_data, indent=2), encoding="utf-8")

    print("\n--- Summary of Pooled REAL_QPU Results ---")
    print(f"Total Completed Observations: {total_shots}")
    print(f"Canonical Counts (00, 01, 10, 11, err): {n_00}, {n_01}, {n_10}, {n_11}, {n_e}")
    print(f"P(feasible): {p_feas:.6f} (Wilson 95%: [{w_feas_low:.6f}, {w_feas_high:.6f}])")
    print(f"P(optimum):  {p_opt:.6f} (Wilson 95%: [{w_opt_low:.6f}, {w_opt_high:.6f}])")
    print(f"P(leakage):  {p_leak:.6f} (Wilson 95%: [{w_leak_low:.6f}, {w_leak_high:.6f}])")
    print(f"E[f|F]:       {e_obj:.6f} (Bootstrap 95%: [{boot_low:.6f}, {boot_high:.6f}])")
    print(f"Run-level P(optimum): mean={mean_p_opt:.6f}, std={std_p_opt:.6f}, t-95=[{t_opt_low:.6f}, {t_opt_high:.6f}]")
    print(f"Exploratory Optimization Signal: {exploratory_signal}")
    print(f"\nResult payload digest:  {result_digest}")
    print(f"Per-job payload digest: {per_job_digest}")


if __name__ == "__main__":
    run_analysis()
