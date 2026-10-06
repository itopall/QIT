"""Read-only recovery of the 12 already completed M1 IBM job results.

This never calls Sampler.run or submits work. The output is post-execution
provenance, not evidence that these fields were retained at execution time.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from qiskit_ibm_runtime import QiskitRuntimeService


HERE = Path(__file__).resolve().parent
EXPECTED_MANIFEST = "772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4"
EXPECTED_COUNTS = {"00": 264, "01": 2135, "10": 558, "11": 115}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def utc(value):
    if value.tzinfo is None:
        raise ValueError("provider datetime lacks timezone")
    return value.astimezone(timezone.utc).isoformat()


def main():
    manifest = json.loads((HERE / "raw/manifest.json").read_text(encoding="utf-8"))
    assert digest(manifest) == EXPECTED_MANIFEST
    assert manifest["backend"] == "ibm_fez" and len(manifest["jobs"]) == 12
    expected_ids = [entry["job_id"] for entry in manifest["jobs"]]
    assert len(set(expected_ids)) == 12

    service = QiskitRuntimeService()
    backend = service.backend("ibm_fez")
    records = []
    pooled = {key: 0 for key in EXPECTED_COUNTS}
    for entry in manifest["jobs"]:
        job_id = entry["job_id"]
        retrieval_started_at = datetime.now(timezone.utc).isoformat()
        job = service.job(job_id)  # Existing job only; no submission.
        assert job.job_id() == job_id and job.status() == "DONE"
        assert job.backend().name == "ibm_fez"
        result = job.result()  # Read-only retrieval of an existing result.
        assert len(result) == 1
        pub = result[0]
        assert set(pub.data.keys()) == {"c"}
        bits = pub.data.c
        counts = {key: int(value) for key, value in bits.get_counts().items()}
        assert counts == entry["raw_counts"]
        assert bits.num_bits == 2 and bits.num_shots == 256
        for key, value in counts.items():
            pooled[key] += value

        spans = result.metadata["execution"]["execution_spans"]
        result_metadata = {
            "version": result.metadata["version"],
            "execution_spans": [
                {"start_provider_iso": span.start.isoformat(),
                 "stop_provider_iso": span.stop.isoformat(),
                 "timezone_in_provider_span":
                     str(span.start.tzinfo) if span.start.tzinfo is not None else None,
                 "size": span.size, "pub_idxs": list(span.pub_idxs)}
                for span in spans
            ],
        }
        array_bytes = bits.array.tobytes(order="C")
        primitive = {
            "type": type(result).__name__,
            "metadata": result_metadata,
            "pubs": [{
                "type": type(pub).__name__, "metadata": pub.metadata,
                "data": {"c": {
                    "type": type(bits).__name__, "num_bits": bits.num_bits,
                    "num_shots": bits.num_shots, "shape": list(bits.array.shape),
                    "dtype": str(bits.array.dtype),
                    "array_base64": base64.b64encode(array_bytes).decode("ascii"),
                    "array_sha256": hashlib.sha256(array_bytes).hexdigest(),
                }},
            }],
        }

        # Historical properties query is keyed to this known job's submitted UTC.
        # It recovers the latest available calibration observation before that time;
        # it does not prove what calibration metadata was retained at execution.
        submitted = datetime.fromisoformat(entry["submission_timestamp_utc"])
        properties = backend.properties(datetime=submitted)
        calibration = {
            "query_timestamp_utc": utc(submitted),
            "historical_properties_last_update_utc":
                utc(properties.last_update_date) if properties is not None else None,
            "retrieval_class": "post_execution_historical_backend_properties",
        }
        records.append({
            "run_number": entry["run_number"], "job_id": job_id,
            "retrieval_started_at_utc": retrieval_started_at,
            "retrieval_completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "backend": "ibm_fez",
            "status_at_retrieval": "DONE",
            "raw_primitive_result_recovered": primitive,
            "provider_counts_cross_check": counts,
            "historical_calibration_query": calibration,
        })
    assert pooled == EXPECTED_COUNTS
    output = {
        "schema": "qit-m1-post-execution-provider-recovery-v1",
        "source_manifest_digest": EXPECTED_MANIFEST,
        "classification": "post_execution_provenance_recovery_not_original_retention",
        "retrieval_methods": ["QiskitRuntimeService.job(id).result()",
                              "backend.properties(datetime=known_job_submission_utc)"],
        "provider_jobs_queried": expected_ids,
        "no_job_submission": True,
        "records": records,
    }
    print(json.dumps(output, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
