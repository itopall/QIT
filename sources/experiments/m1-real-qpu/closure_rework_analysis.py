"""Offline completion of the frozen M1 REAL_QPU reporting contract.

Reads accepted artifacts only. It never contacts IBM, samples, or writes a file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path

from scipy.stats import t


SOURCES = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
Z = 1.9599639845
BASIS = ("00", "01", "10", "11")
RATES = ("p_00", "p_01", "p_10", "p_11", "p_feasible", "p_improving",
         "p_optimum", "p_leakage", "p_decode_error")
EXPECTED = {
    "protocol": "359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884",
    "config": "1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16",
    "lock": "8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25",
    "ideal": "b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1",
    "ideal_seeds": "cf3e16524fba7a6efdf7cc8548a6d45466743bbe2d5473637f6e844bcd78782a",
    "noise": "20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54",
    "noise_seeds": "54eb48a7c2e4c8dbf07b2b906c09700460441598fa0039bc3c4ec68d1ad710e7",
    "freeze": "f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2",
    "manifest": "772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4",
    "result": "962c23307324295428b54880af46e21b975feccef9a396fc1c47ce9de4b0b12f",
    "per_job": "769dbb6120eb4baadf2e8a452f456d981595f57e919768f059f9ba72f4112b5a",
    "qasm": "43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564",
}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(name: str, value: str) -> None:
    assert value == EXPECTED[name], (name, value, EXPECTED[name])


def wilson(k: int, n: int) -> list[float]:
    assert 0 <= k <= n and n > 0
    p = k / n
    d = 1 + Z * Z / n
    middle = (p + Z * Z / (2 * n)) / d
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [max(0.0, middle - half), min(1.0, middle + half)]


def rate_counts(counts: dict[str, int], n: int) -> dict[str, int]:
    assert set(counts) == {*BASIS, "decode_errors"}
    assert sum(counts.values()) == n
    return {
        "p_00": counts["00"], "p_01": counts["01"],
        "p_10": counts["10"], "p_11": counts["11"],
        "p_feasible": counts["00"] + counts["01"] + counts["10"],
        "p_improving": counts["01"], "p_optimum": counts["01"],
        "p_leakage": counts["11"], "p_decode_error": counts["decode_errors"],
    }


def run_summary(values: list[float]) -> dict:
    assert len(values) == 12
    mean = statistics.mean(values)
    sd = statistics.stdev(values)
    se = sd / math.sqrt(12)
    half = t.ppf(0.975, 11) * se
    return {"mean": mean, "sample_sd": sd, "se": se, "df": 11,
            "min": min(values), "max": max(values),
            "student_t_95": [mean - half, mean + half],
            "student_t_95_clipped_rate": [max(0.0, mean - half), min(1.0, mean + half)]}


def welch(a: list[float], b: list[float]) -> dict:
    assert len(a) == len(b) == 12
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    xa, xb = va / 12, vb / 12
    se = math.sqrt(xa + xb)
    if se == 0:
        # A Welch t statistic has an undefined 0/0 standard error here.
        return {"qpu_mean": ma, "reference_mean": mb, "difference": ma - mb,
                "se": 0.0, "df": None, "welch_95": None,
                "missing_reason": "both_repeat_variances_zero"}
    df = (xa + xb) ** 2 / (xa * xa / 11 + xb * xb / 11)
    half = t.ppf(0.975, df) * se
    return {"qpu_mean": ma, "reference_mean": mb, "difference": ma - mb,
            "se": se, "df": df, "welch_95": [ma - mb - half, ma - mb + half]}


def main() -> dict:
    check("protocol", file_digest(SOURCES / "QIT_M1_BENCHMARK_PROTOCOL.md"))
    check("config", digest(read_json(SOURCES / "QIT_M1_BENCHMARK_CONFIG.json")))
    lock = read_json(SOURCES / "experiments/m1-parameter-lock/parameter_lock.json")
    check("lock", digest(lock))
    assert lock["selected_parameter_point"]["grid_index"] == 11
    check("qasm", file_digest(SOURCES / "experiments/m1-transpiled-resource/transpiled_circuit.qasm"))
    check("freeze", digest(read_json(HERE / "real_qpu_execution_config.json")))
    result = read_json(HERE / "real_qpu_result.json")
    per_job = read_json(HERE / "per_job_results.json")
    manifest = read_json(HERE / "raw/manifest.json")
    check("result", digest(result))
    check("per_job", digest(per_job))
    check("manifest", digest(manifest))
    assert result["execution_freeze_digest"] == manifest["execution_freeze_digest"] == EXPECTED["freeze"]
    assert result["target_circuit_sha256"] == manifest["circuit_sha256"] == EXPECTED["qasm"]

    ideal = read_json(SOURCES / "experiments/m1-ideal-shots/ideal_shots.json")
    ideal_rows = read_json(SOURCES / "experiments/m1-ideal-shots/per_seed_results.json")
    noise = read_json(SOURCES / "experiments/m1-noise-model/noise_model_result.json")
    noise_rows = read_json(SOURCES / "experiments/m1-noise-model/per_seed_results.json")
    for name, wrapped in (("ideal", ideal), ("ideal_seeds", ideal_rows),
                          ("noise", noise), ("noise_seeds", noise_rows)):
        check(name, digest(wrapped["payload"]))
        assert wrapped["canonical_digest"] == EXPECTED[name]
    assert ideal["payload"]["parameter_lock_digest"] == EXPECTED["lock"]
    assert noise["payload"]["upstream"]["parameter_lock_digest"] == EXPECTED["lock"]

    submissions = read_json(HERE / "raw/submissions.json")
    assert len(manifest["jobs"]) == len(per_job["jobs"]) == len(submissions) == 12
    assert len(list((HERE / "raw").glob("job_*.json"))) == 12
    jobs = []
    totals = {b: 0 for b in BASIS}
    totals["decode_errors"] = 0
    for i, (entry, published, submitted) in enumerate(
            zip(manifest["jobs"], per_job["jobs"], submissions), 1):
        assert entry["run_number"] == published["run_number"] == submitted["run_number"] == i
        path = HERE / "raw" / f"job_{i:02d}_{entry['job_id']}.json"
        raw = read_json(path)
        for key in ("job_id", "requested_shots", "completed_shots", "raw_counts",
                    "submission_timestamp_utc", "completion_timestamp_utc", "retry_of"):
            assert entry[key] == raw[key]
        for key in ("job_id", "requested_shots", "completed_shots",
                    "submission_timestamp_utc", "completion_timestamp_utc", "retry_of"):
            assert entry[key] == submitted[key]
        assert submitted["status"] == "DONE" and entry["retry_of"] is None
        assert entry["requested_shots"] == entry["completed_shots"] == 256
        counts = {b: raw["raw_counts"].get(b, 0) for b in BASIS}
        counts["decode_errors"] = sum(v for k, v in raw["raw_counts"].items() if k not in BASIS)
        assert counts == published["counts"]
        n = entry["completed_shots"]
        numerators = rate_counts(counts, n)
        observed_feasible_costs = [cost for bit, cost in (("00", 4), ("01", 1), ("10", 2))
                                   if counts[bit] > 0]
        for bit in totals:
            totals[bit] += counts[bit]
        jobs.append({"run_number": i, "job_id": entry["job_id"],
                     "raw_file_sha256": file_digest(path), "completed_shots": n,
                     "submitted_at_utc": entry["submission_timestamp_utc"],
                     "provider_running_at_utc": raw["metrics"]["timestamps"].get("running"),
                     "completed_at_utc": entry["completion_timestamp_utc"],
                     "counts": counts, "rates": {k: numerators[k] / n for k in RATES},
                     "wilson_95": {k: wilson(numerators[k], n) for k in RATES},
                     "best_feasible_objective": min(observed_feasible_costs, default=None),
                     "time_to_first_feasible": None,
                     "time_to_first_feasible_missing_reason":
                         "retained_counts_have_no_per_shot_timestamps"})
    assert sum(totals.values()) == manifest["total_shots_completed"] == 3072
    assert [totals[b] for b in BASIS] == [264, 2135, 558, 115]
    assert totals["decode_errors"] == 0
    assert result["counts"] == totals

    def sampled_rates(rows: list[dict]) -> dict[str, list[float]]:
        assert len(rows) == 12
        values = {key: [] for key in RATES}
        for row in rows:
            n = row["completed_shots"]
            counts = dict(row["canonical_counts"])
            counts["decode_errors"] = row["decode_error_count"]
            numerators = rate_counts(counts, n)
            assert n == 256
            for key in RATES:
                values[key].append(numerators[key] / n)
        return values

    qpu_values = {k: [job["rates"][k] for job in jobs] for k in RATES}
    ideal_values = sampled_rates(ideal_rows["payload"])
    noise_values = sampled_rates(noise_rows["payload"])
    statevector = lock["selection_metrics"]
    reference_rates = {"p_00": statevector["p_00"], "p_01": statevector["p_01"],
                       "p_10": statevector["p_10"], "p_11": statevector["p_11"],
                       "p_feasible": statevector["p_feasible"],
                       "p_improving": statevector["p_improving"],
                       "p_optimum": statevector["p_optimum"],
                       "p_leakage": statevector["p_11"]}
    vs_statevector = {}
    for key, baseline in reference_rates.items():
        summary = run_summary(qpu_values[key])
        vs_statevector[key] = {
            "qpu_pooled_minus_exact": rate_counts(totals, 3072)[key] / 3072 - baseline,
            "qpu_repeat_mean_minus_exact": summary["mean"] - baseline,
            "se": summary["se"], "df": 11,
            "student_t_95": [bound - baseline for bound in summary["student_t_95"]],
            "exact_reference": baseline,
        }

    return {
        "schema": "qit-m1-real-qpu-closure-rework-statistics-v1",
        "method": "offline_retained_counts_only",
        "accepted_digests": EXPECTED,
        "counts": totals, "completed_jobs": 12, "completed_shots": 3072,
        "pooled_rates": {k: rate_counts(totals, 3072)[k] / 3072 for k in RATES},
        "pooled_wilson_95": {k: wilson(rate_counts(totals, 3072)[k], 3072)
                             for k in RATES},
        "per_job": jobs,
        "qpu_run_statistics": {key: run_summary(qpu_values[key]) for key in RATES},
        "noise_model_run_statistics": {key: run_summary(noise_values[key]) for key in RATES},
        "comparisons": {
            "ideal_statevector": vs_statevector,
            "ideal_shots": {key: welch(qpu_values[key], ideal_values[key]) for key in RATES},
            "noise_model": {key: welch(qpu_values[key], noise_values[key]) for key in RATES},
        },
        "comparison_scope": {
            "ideal_statevector": "exact probability; one-sample QPU repeat t interval shifted by exact reference",
            "ideal_shots": "independent 12-versus-12 repeat-mean Welch interval",
            "noise_model": "independent 12-versus-12 repeat-mean Welch interval",
            "p_decode_error_vs_statevector": "not_applicable_to_unmeasured_statevector",
            "zero_variance_welch": "undefined t interval reported null; no artificial zero-width interval",
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    output = main()
    if args.summary:
        print("PASS: 12 retained jobs, 3072 shots, accepted digests and raw linkage")
        print("counts:", output["counts"])
        for label in ("ideal_statevector", "ideal_shots", "noise_model"):
            c = output["comparisons"][label]["p_optimum"]
            print(label, "p_optimum difference:", c)
    else:
        print(json.dumps(output, indent=2, sort_keys=True, allow_nan=False))
