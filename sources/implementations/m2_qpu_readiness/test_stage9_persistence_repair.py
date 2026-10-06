"""Comprehensive validation of Stage 9 result-time provenance persistence repair.

Covers:
- Provider metadata type coverage (datetime naive/aware, enums, tuples, sets, bytes, complex, numpy scalars/arrays, non-finite floats, ExecutionSpans).
- Deterministic canonical serialization and round-trip preservation.
- Negative fail-closed tests (unsupported types, non-finite floats, corrupted digests, missing fields).
- Result-time atomicity and state progression.
- End-to-end dry-run with provider-compatible fixtures matching failed job db2j7c42ljfc73d4ij4g.
- Process restart / idempotency safety (remaining 9 jobs deterministic, no duplicate submission, job 1 not retried).
- Free-plan guards regression.
- Historical job classification preservation (DEC-0019).
"""
from __future__ import annotations
import base64
import copy
import datetime
import enum
import hashlib
import json
import math
import os
import pickle
import sys
import tempfile
from pathlib import Path
import pytest
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'implementations/dev_profiler'))

import provenance
from provenance import (
    canonical,
    canonical_form,
    digest,
    load_record,
    make_record,
    persist_record,
    reconstruct_raw,
    restore_canonical,
    serialize_raw,
    REQUIRED,
)
import execute_stage9
from test_readiness import fixtures

READY = ROOT / 'experiments/m2_stage7_readiness'
OUT = ROOT / 'experiments/m2_stage9_real_qpu'


class SampleEnum(enum.Enum):
    FIRST = "val_1"
    SECOND = 42


def test_provider_type_coverage_round_trip():
    """Validates deterministic canonicalization and round-trip preservation across all provider types."""
    dt_naive = datetime.datetime(2026, 10, 6, 17, 45, 23, 556271)
    dt_aware = datetime.datetime(2026, 10, 6, 20, 45, 23, 556271, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
    d_obj = datetime.date(2026, 10, 6)
    t_obj = datetime.time(17, 45, 23, 556271)

    complex_val = complex(3.14, -2.718)
    np_complex_val = np.complex128(complex_val)
    bytes_val = b"\x00\x01\x02\xff\xfe"
    bytearray_val = bytearray(b"bytearray_payload")

    payload = {
        "null_val": None,
        "bool_val": True,
        "np_bool_val": np.bool_(False),
        "int_val": 42,
        "np_int_val": np.int64(1024),
        "float_val": 3.14159,
        "np_float_val": np.float64(2.71828),
        "str_val": "ibm_fez_metadata",
        "datetime_naive": dt_naive,
        "datetime_aware": dt_aware,
        "date_val": d_obj,
        "time_val": t_obj,
        "enum_val": SampleEnum.FIRST,
        "tuple_val": (1, "two", (3, 4)),
        "list_val": [5, "six", [7, 8]],
        "set_val": {9, 10, 11},
        "frozenset_val": frozenset({"alpha", "beta"}),
        "complex_val": complex_val,
        "np_complex_val": np_complex_val,
        "bytes_val": bytes_val,
        "bytearray_val": bytearray_val,
        "ndarray_val": np.array([[1, 2], [3, 4]], dtype=np.int32),
        "nested_dict": {"sub": {"key": [1, 2, 3]}},
    }

    c_repr = canonical_form(payload)
    # Must serialize cleanly to canonical JSON bytes
    raw_json_bytes = canonical(payload)
    assert isinstance(raw_json_bytes, bytes)
    assert hashlib.sha256(raw_json_bytes).hexdigest() == digest(payload)

    # Determinism: repeating yields identical bytes and hash
    assert canonical(payload) == raw_json_bytes

    # Round trip
    restored = restore_canonical(c_repr)
    assert restored["null_val"] is None
    assert restored["bool_val"] is True
    assert restored["np_bool_val"] is False
    assert restored["int_val"] == 42
    assert restored["np_int_val"] == 1024
    assert restored["float_val"] == 3.14159
    assert abs(restored["np_float_val"] - 2.71828) < 1e-9
    assert restored["str_val"] == "ibm_fez_metadata"

    assert restored["datetime_naive"] == dt_naive
    # Aware datetime preserved in UTC
    assert restored["datetime_aware"] == dt_aware.astimezone(datetime.timezone.utc)
    assert restored["date_val"] == d_obj
    assert restored["time_val"] == t_obj

    assert restored["tuple_val"] == (1, "two", (3, 4))
    assert restored["list_val"] == [5, "six", [7, 8]]
    assert restored["set_val"] == {9, 10, 11}
    assert restored["frozenset_val"] == frozenset({"alpha", "beta"})
    assert restored["complex_val"] == complex_val
    assert restored["np_complex_val"] == complex_val
    assert restored["bytes_val"] == bytes_val
    assert restored["bytearray_val"] == bytes(bytearray_val)
    assert np.array_equal(restored["ndarray_val"], payload["ndarray_val"])
    assert restored["nested_dict"] == payload["nested_dict"]


def test_fail_closed_unsupported_types():
    """Unsupported or non-finite types must fail closed with explicit errors."""
    class UnsupportedCustom:
        pass

    with pytest.raises(TypeError, match="Unsupported type"):
        canonical_form(UnsupportedCustom())

    with pytest.raises(ValueError, match="Non-finite float"):
        canonical_form(float('nan'))

    with pytest.raises(ValueError, match="Non-finite float"):
        canonical_form(float('inf'))

    with pytest.raises(ValueError, match="Non-finite complex"):
        canonical_form(complex(1.0, float('nan')))

    with pytest.raises(TypeError, match="Dict key of unsupported type"):
        canonical_form({(1, 2): "invalid_key"})


def test_failed_job_db2j7c42ljfc73d4ij4g_fixture_replay_and_roundtrip():
    """Uses the exact raw payload recovered from db2j7c42ljfc73d4ij4g to verify result-time persistence."""
    recovered_path = OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_post_execution_recovery.json'
    assert recovered_path.exists()
    recovered_data = json.loads(recovered_path.read_text())

    raw_pickle_bytes = base64.b64decode(recovered_data['raw_primitive_result_recovered']['pickle_base64'])
    primitive_result = pickle.loads(raw_pickle_bytes)

    # Notice primitive_result contains ExecutionSpans with DoubleSliceSpan in metadata
    serialized_raw = serialize_raw(primitive_result)
    assert serialized_raw['type'] == 'PrimitiveResult'
    assert 'execution' in serialized_raw['metadata']

    reconstructed = reconstruct_raw(serialized_raw)
    assert reconstructed[0].data.c.num_shots == 1024
    assert reconstructed[0].data.c.num_bits == 12
    assert reconstructed.metadata['execution']['execution_spans'] == primitive_result.metadata['execution']['execution_spans']

    # Test full record persistence with real backend properties snapshot containing datetimes
    props_with_dt = {
        'last_update_date': datetime.datetime(2026, 10, 6, 20, 41, 1, tzinfo=datetime.timezone.utc),
        'qubits': [[{'date': datetime.datetime(2026, 10, 6, 5, 13, 38, tzinfo=datetime.timezone.utc), 'name': 'T1', 'unit': 'us', 'value': 120.5}]],
        'general': [{'date': datetime.datetime(2026, 10, 6, 5, 13, 38, tzinfo=datetime.timezone.utc), 'name': 'version', 'value': '1.3.37'}]
    }

    manifest = json.loads((READY / 'measured_circuit_manifest.json').read_text())['results']
    x = manifest['SLOT-EVAL-N3-MED-01']
    metadata = {
        'job_id': 'db2j7c42ljfc73d4ij4g',
        'backend_name': 'ibm_fez',
        'backend_version_metadata': {'backend_version': '1.3.37', 'runtime_job_metrics': recovered_data['job_metrics']},
        'execution_timestamp_utc': '2026-10-06T17:45:43.577408Z',
        'backend_properties_snapshot': props_with_dt,
        'calibration_timestamp': props_with_dt['last_update_date'],
        'transpiled_circuit_qasm': (READY / x['qasm_file']).read_text(),
        'physical_layout': {
            'measurement_physical_to_classical': x['measurement_physical_to_classical'],
            'final_logical_to_physical': x['final_layout'],
            'active_physical_qubits': x['active_physical_qubits']
        },
        'execution_configuration': {
            'p': 1, 'gamma': 0.7, 'beta': 0.3, 'optimization_level': 3,
            'seed_transpiler': 20261001, 'shots_per_job': 1024, 'mitigation': None
        },
        'shot_count': 1024,
        'parameter_policy_id': 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV',
        'instance_id': x['accepted_instance_id'],
        'instance_digest': x['instance_digest'],
        'software_runtime_versions': {'qiskit': '1.0.0', 'qiskit_ibm_runtime': '0.49.0'}
    }

    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / 'test_job_raw.json'
        persisted = persist_record(target, primitive_result, metadata, evidence_class='REAL_QPU')
        assert target.exists()
        loaded = load_record(target)
        assert loaded['completed_shots'] == 1024
        assert loaded['raw_counts_derived_independently'] == recovered_data['raw_counts_derived_independently']
        assert loaded['integrity']['raw_result_sha256'] == digest(loaded['raw_primitive_result'])
        assert loaded['integrity']['record_sha256'] == digest({k: v for k, v in loaded.items() if k != 'integrity'})


def test_atomicity_and_fail_closed_transitions():
    """Verifies state progression and fail-closed atomicity on injected errors."""
    primitive, metadata = fixtures()
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / 'atomic_job.json'
        state_file = target.with_suffix('.capture_state')

        # Successful path
        persist_record(target, primitive, metadata, evidence_class='LOCAL_PROVENANCE_FIXTURE')
        assert target.exists()
        assert state_file.exists()
        assert state_file.read_text().strip() == 'PROVENANCE_PERSISTED_AND_VERIFIED'

        # Attempt overwrite must fail closed (cannot overwrite existing raw record)
        with pytest.raises(FileExistsError):
            persist_record(target, primitive, metadata, evidence_class='LOCAL_PROVENANCE_FIXTURE')

        # Corrupted digest fail-closed
        corrupted = json.loads(target.read_text())
        corrupted['raw_counts_derived_independently']['000000000000'] = 999
        target.write_text(json.dumps(corrupted))
        with pytest.raises(ValueError, match="integrity digest mismatch"):
            load_record(target)

        # Missing mandatory field in metadata
        blocked_target = Path(td) / 'blocked.json'
        bad_meta = copy.deepcopy(metadata)
        bad_meta.pop('calibration_timestamp')
        with pytest.raises(ValueError, match="missing mandatory"):
            persist_record(blocked_target, primitive, bad_meta, evidence_class='LOCAL_PROVENANCE_FIXTURE')
        assert not blocked_target.exists()

        # Injected non-JSON unsupported metadata
        class RandomObj:
            pass
        bad_meta2 = copy.deepcopy(metadata)
        bad_meta2['backend_version_metadata']['bad'] = RandomObj()
        with pytest.raises(TypeError, match="Unsupported type"):
            persist_record(blocked_target, primitive, bad_meta2, evidence_class='LOCAL_PROVENANCE_FIXTURE')
        assert not blocked_target.exists()


def test_historical_job_db2j7c42ljfc73d4ij4g_classification_preserved():
    """Verifies DEC-0019 compliance: historical job is NOT altered or promoted."""
    recovery = json.loads((OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_post_execution_recovery.json').read_text())
    assert recovery['evidence_class'] == 'POST_EXECUTION_PROVENANCE_RECOVERY'
    assert recovery['satisfies_mandatory_result_time_capture'] is False
    assert recovery['job_id'] == 'db2j7c42ljfc73d4ij4g'

    analysis = json.loads((OUT / 'partial_recovered_job_analysis.json').read_text())
    assert analysis['evidence_class'] == 'POST_EXECUTION_PROVENANCE_RECOVERY'
    assert analysis['canonical_real_qpu_evidence_ready'] is False

    # Ensure no raw canonical file was created for job 1
    assert not (OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_raw.json').exists()


def test_restart_safety_and_idempotency():
    """Verifies that after process restart, job 1 is recognized as completed/stopped and idempotency holds."""
    submissions = sorted(OUT.glob('*_submission.json'))
    assert len(submissions) == 10
    sub1 = json.loads((OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json').read_text())
    assert sub1['job_id'] == 'db2j7c42ljfc73d4ij4g'
    assert sub1['slot'] == 'SLOT-EVAL-N3-MED-01'
    assert sub1['repeat'] == 1

    # Restart check: compute_remaining_sequence on completed directory returns 0 remaining jobs (idempotent)
    remaining = execute_stage9.compute_remaining_sequence(OUT)
    assert len(remaining) == 0

    # Sequence logic check on simulated stop state (only job 1 submitted)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        (tmp_path / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json').write_text(
            (OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json').read_text()
        )
        simulated_remaining = execute_stage9.compute_remaining_sequence(tmp_path)
        assert len(simulated_remaining) == 9
        assert simulated_remaining[0] == (2, 'SLOT-EVAL-N3-MED-01', 2)
        assert simulated_remaining[-1] == (10, 'SLOT-EVAL-N4-MED-01', 5)


def test_free_plan_guards():
    """Verifies that execute_stage9 rejects non-Open, paid, or insufficient quota accounts."""
    class MockService:
        def __init__(self, crn=execute_stage9.CRN, plan='open', pricing='free', remaining_sec=500):
            self._crn = crn
            self._plan = plan
            self._pricing = pricing
            self._remaining = remaining_sec

        def active_account(self):
            return {'instance': self._crn}

        def active_instance(self):
            return self._crn

        def instances(self):
            return [{'crn': self._crn, 'name': 'open-instance', 'plan': self._plan, 'pricing_type': self._pricing}]

        def usage(self):
            return {
                'instance_id': self._crn,
                'usage_limit_reached': False,
                'usage_limit_seconds': 600,
                'usage_remaining_seconds': self._remaining
            }

        def backend(self, name):
            class Status:
                operational = True
                status_msg = 'active'
            class Backend:
                name = 'ibm_fez'
                backend_version = '1.3.37'
                def status(self):
                    return Status()
            return Backend()

    # Valid free account passes
    b, obs = execute_stage9.account_check(MockService(), 9)
    assert b.name == 'ibm_fez'

    # Non-open plan fails
    with pytest.raises(AssertionError):
        execute_stage9.account_check(MockService(plan='paid'), 9)

    # Non-free pricing fails
    with pytest.raises(AssertionError):
        execute_stage9.account_check(MockService(pricing='paid'), 9)

    # Insufficient quota fails (9 * 50 = 450 required)
    with pytest.raises(AssertionError):
        execute_stage9.account_check(MockService(remaining_sec=400), 9)

    # Wrong CRN fails
    with pytest.raises(AssertionError):
        execute_stage9.account_check(MockService(crn='wrong_crn'), 9)
