"""Offline, fail-closed PrimitiveResult capture and replay. No provider API."""
from __future__ import annotations
import base64
import copy
import datetime
import enum
import hashlib
import json
import math
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any
import numpy as np
from qiskit.primitives import PrimitiveResult, PubResult
from qiskit.primitives.containers import BitArray, DataBin

REQUIRED = (
    'job_id', 'backend_name', 'backend_version_metadata', 'execution_timestamp_utc',
    'backend_properties_snapshot', 'calibration_timestamp', 'transpiled_circuit_qasm',
    'physical_layout', 'execution_configuration', 'shot_count', 'parameter_policy_id',
    'instance_id', 'instance_digest', 'software_runtime_versions'
)


def canonical_form(obj: Any) -> Any:
    """Recursively converts metadata/payload values into a deterministic, type-annotated canonical form.

    Fails closed on any unsupported type. No repr() or memory addresses used.
    """
    if obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        val = float(obj)
        if not math.isfinite(val):
            raise ValueError(f"Non-finite float value not supported in canonical form: {val}")
        return val
    if isinstance(obj, (complex, np.complexfloating)):
        c = complex(obj)
        if not (math.isfinite(c.real) and math.isfinite(c.imag)):
            raise ValueError(f"Non-finite complex value not supported in canonical form: {c}")
        return {"__type__": "complex", "real": c.real, "imag": c.imag}
    if isinstance(obj, (bytes, bytearray)):
        return {"__type__": "bytes", "data_base64": base64.b64encode(bytes(obj)).decode("ascii")}
    if isinstance(obj, datetime.datetime):
        if obj.tzinfo is not None:
            # Deterministic UTC representation for timezone-aware datetimes
            obj_utc = obj.astimezone(datetime.timezone.utc)
            iso = obj_utc.isoformat()
        else:
            iso = obj.isoformat()
        return {"__type__": "datetime", "iso": iso}
    if isinstance(obj, datetime.date) and not isinstance(obj, datetime.datetime):
        return {"__type__": "date", "iso": obj.isoformat()}
    if isinstance(obj, datetime.time):
        return {"__type__": "time", "iso": obj.isoformat()}
    if isinstance(obj, enum.Enum):
        return {
            "__type__": "Enum",
            "enum_class": type(obj).__name__,
            "name": obj.name,
            "value": canonical_form(obj.value)
        }
    if isinstance(obj, tuple):
        return {"__type__": "tuple", "items": [canonical_form(x) for x in obj]}
    if isinstance(obj, list):
        return [canonical_form(x) for x in obj]
    if isinstance(obj, (set, frozenset)):
        items = [canonical_form(x) for x in obj]
        items.sort(key=lambda x: json.dumps(x, sort_keys=True, separators=(',', ':')))
        return {"__type__": type(obj).__name__, "items": items}
    if isinstance(obj, np.ndarray):
        return {
            "__type__": "ndarray",
            "shape": list(obj.shape),
            "dtype": str(obj.dtype),
            "data_base64": base64.b64encode(np.ascontiguousarray(obj).tobytes()).decode("ascii")
        }
    if isinstance(obj, dict):
        res = {}
        for k, v in obj.items():
            if not isinstance(k, (str, int, float, bool, type(None))):
                raise TypeError(f"Dict key of unsupported type {type(k).__name__}: {k!r}")
            res[str(k)] = canonical_form(v)
        return res
    if hasattr(obj, '__class__') and obj.__class__.__name__ == 'DoubleSliceSpan':
        return {
            "__type__": "DoubleSliceSpan",
            "start": canonical_form(obj.start),
            "stop": canonical_form(obj.stop),
            "data_slices": {
                str(k): [
                    list(shape),
                    {"start": s1.start, "stop": s1.stop, "step": s1.step},
                    {"start": s2.start, "stop": s2.stop, "step": s2.step}
                ]
                for k, (shape, s1, s2) in obj._data_slices.items()
            }
        }
    if hasattr(obj, '__class__') and obj.__class__.__name__ == 'ExecutionSpans':
        return {
            "__type__": "ExecutionSpans",
            "spans": [canonical_form(s) for s in obj]
        }
    if isinstance(obj, slice):
        return {"__type__": "slice", "start": obj.start, "stop": obj.stop, "step": obj.step}
    raise TypeError(f"Unsupported type for canonicalization: {type(obj).__name__}")


def restore_canonical(obj: Any) -> Any:
    """Restores canonical typed representations back into runtime objects."""
    if isinstance(obj, dict):
        if "__type__" in obj:
            t = obj["__type__"]
            if t == "datetime":
                return datetime.datetime.fromisoformat(obj["iso"])
            if t == "date":
                return datetime.date.fromisoformat(obj["iso"])
            if t == "time":
                return datetime.time.fromisoformat(obj["iso"])
            if t == "complex":
                return complex(obj["real"], obj["imag"])
            if t == "bytes":
                return base64.b64decode(obj["data_base64"].encode("ascii"))
            if t == "tuple":
                return tuple(restore_canonical(x) for x in obj["items"])
            if t in ("set", "frozenset"):
                s = {restore_canonical(x) for x in obj["items"]}
                return frozenset(s) if t == "frozenset" else s
            if t == "ndarray":
                arr = np.frombuffer(base64.b64decode(obj["data_base64"]), dtype=np.dtype(obj["dtype"]))
                return arr.reshape(obj["shape"])
            if t == "slice":
                return slice(obj["start"], obj["stop"], obj["step"])
            if t == "DoubleSliceSpan":
                from qiskit_ibm_runtime.execution_span.double_slice_span import DoubleSliceSpan
                start = restore_canonical(obj["start"])
                stop = restore_canonical(obj["stop"])
                slices = {}
                for k, v in obj["data_slices"].items():
                    shape = tuple(v[0])
                    s1 = slice(v[1]["start"], v[1]["stop"], v[1]["step"])
                    s2 = slice(v[2]["start"], v[2]["stop"], v[2]["step"])
                    slices[int(k)] = (shape, s1, s2)
                return DoubleSliceSpan(start, stop, slices)
            if t == "ExecutionSpans":
                from qiskit_ibm_runtime.execution_span.execution_spans import ExecutionSpans
                spans = [restore_canonical(s) for s in obj["spans"]]
                return ExecutionSpans(spans)
        return {k: restore_canonical(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [restore_canonical(x) for x in obj]
    return obj


def canonical(x: Any) -> bytes:
    """Encodes canonical representation deterministically into UTF-8 JSON bytes."""
    c = canonical_form(x)
    return json.dumps(c, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('utf-8')


def digest(x: Any) -> str:
    """Returns SHA-256 hex digest of the canonical encoding."""
    return hashlib.sha256(canonical(x)).hexdigest()


def _metadata_check(metadata: dict) -> None:
    if not isinstance(metadata, dict):
        raise ValueError('metadata must be dict')
    missing = [k for k in REQUIRED if k not in metadata or metadata[k] in (None, '', {}, [])]
    if missing:
        raise ValueError('missing mandatory execution-time provenance: ' + ','.join(missing))
    if metadata['shot_count'] <= 0:
        raise ValueError('invalid shot count')
    if metadata['execution_configuration'].get('shots_per_job') != metadata['shot_count']:
        raise ValueError('shot configuration mismatch')
    props = metadata['backend_properties_snapshot']
    if props.get('last_update_date'):
        cal_ts = metadata['calibration_timestamp']
        prop_ts = props['last_update_date']
        # Compare canonical forms so that aware/naive datetime or string representations match
        if canonical_form(cal_ts) != canonical_form(prop_ts):
            raise ValueError('calibration timestamp mismatch')
    if metadata['parameter_policy_id'] != 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV':
        raise ValueError('policy mismatch')
    if metadata['execution_configuration'].get('p') != 1 or (
        metadata['execution_configuration'].get('gamma'), metadata['execution_configuration'].get('beta')
    ) != (0.7, 0.3):
        raise ValueError('frozen pair mismatch')
    if metadata['execution_configuration'].get('optimization_level') != 3 or metadata[
        'execution_configuration'
    ].get('seed_transpiler') != 20261001:
        raise ValueError('transpiler mismatch')
    if metadata['execution_configuration'].get('mitigation') not in (None, 'none'):
        raise ValueError('mitigation prohibited')
    canonical(metadata)


def serialize_raw(result: PrimitiveResult) -> dict:
    if not isinstance(result, PrimitiveResult) or len(result) != 1:
        raise ValueError('expected one PrimitiveResult PUB')
    pubs = []
    for pub in result:
        fields = {}
        for name, val in pub.data.items():
            if not isinstance(val, BitArray):
                raise ValueError('non-BitArray result field: ' + name)
            a = val.array
            fields[name] = {
                'type': 'BitArray',
                'num_bits': val.num_bits,
                'shape': list(a.shape),
                'dtype': str(a.dtype),
                'array_base64': base64.b64encode(a.tobytes(order='C')).decode('ascii'),
                'num_shots': val.num_shots
            }
        if set(fields) != {'c'}:
            raise ValueError('expected one c-register BitArray')
        pubs.append({'data': fields, 'metadata': canonical_form(pub.metadata)})
    raw = {
        'type': 'PrimitiveResult',
        'metadata': canonical_form(result.metadata),
        'pub_results': pubs
    }
    canonical(raw)
    return raw


def reconstruct_raw(raw: dict) -> PrimitiveResult:
    pubs = []
    for pub in raw['pub_results']:
        fields = {}
        for name, field in pub['data'].items():
            a = np.frombuffer(
                base64.b64decode(field['array_base64'], validate=True),
                dtype=np.dtype(field['dtype'])
            ).copy().reshape(field['shape'])
            fields[name] = BitArray(a, field['num_bits'])
        pubs.append(PubResult(DataBin(**fields), metadata=restore_canonical(pub['metadata'])))
    return PrimitiveResult(pubs, metadata=restore_canonical(raw['metadata']))


def independent_counts(bitarray: BitArray) -> dict[str, int]:
    return dict(sorted(Counter(bitarray.get_bitstrings()).items()))


def make_record(result: PrimitiveResult, metadata: dict, evidence_class: str = 'REAL_QPU') -> dict:
    _metadata_check(metadata)
    if evidence_class not in ('REAL_QPU', 'LOCAL_PROVENANCE_FIXTURE'):
        raise ValueError('evidence class')
    if evidence_class == 'REAL_QPU':
        manifest = json.loads(
            (Path(__file__).resolve().parents[2] / 'experiments/m2_stage7_readiness/measured_circuit_manifest.json').read_text()
        )['results']
        matches = [
            x for x in manifest.values()
            if (x['accepted_instance_id'], x['instance_digest']) == (metadata['instance_id'], metadata['instance_digest'])
        ]
        if len(matches) != 1 or metadata['backend_name'] != 'ibm_fez' or metadata['shot_count'] != 1024:
            raise ValueError('hardware slot/backend/shot mismatch')
        expected = matches[0]
        if hashlib.sha256(metadata['transpiled_circuit_qasm'].encode()).hexdigest() != expected['qasm_sha256']:
            raise ValueError('frozen QASM mismatch')
        if metadata['physical_layout'].get('measurement_physical_to_classical') != expected['measurement_physical_to_classical']:
            raise ValueError('physical layout mismatch')
    raw = serialize_raw(result)
    bitarray = result[0].data.c
    if bitarray.num_shots != metadata['shot_count']:
        raise ValueError('raw shot count mismatch')
    if bitarray.num_bits != len(metadata['physical_layout']['measurement_physical_to_classical']):
        raise ValueError('raw bit width mismatch')
    counts = independent_counts(bitarray)
    if counts != dict(sorted(bitarray.get_counts().items())):
        raise ValueError('independent counts mismatch')
    c_meta = canonical_form(metadata)
    record = {
        'schema': 'qit-m2-real-qpu-provenance-v1',
        'evidence_class': evidence_class,
        'hardware_evidence': evidence_class == 'REAL_QPU',
        'metadata': c_meta,
        'raw_primitive_result': raw,
        'raw_counts_derived_independently': counts,
        'completed_shots': bitarray.num_shots,
        'qasm_sha256': hashlib.sha256(metadata['transpiled_circuit_qasm'].encode()).hexdigest()
    }
    record['integrity'] = {
        'raw_result_sha256': digest(raw),
        'record_sha256': digest(record)
    }
    return record


def persist_record(path: Path | str, result: PrimitiveResult, metadata: dict, evidence_class: str = 'REAL_QPU') -> dict:
    record = make_record(result, metadata, evidence_class)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    state_file = path.with_suffix('.capture_state')
    state_file.write_text('RESULT_CAPTURE_IN_PROGRESS\n')
    fd, tmp = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(record, f, indent=2, sort_keys=True, allow_nan=False)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, path)
    finally:
        os.unlink(tmp)
    # Verification pass before declaring complete
    load_record(path)
    state_file.write_text('PROVENANCE_PERSISTED_AND_VERIFIED\n')
    return record


def load_record(path: Path | str) -> dict:
    record = json.loads(Path(path).read_text())
    integ = record['integrity']
    body = {k: v for k, v in record.items() if k != 'integrity'}
    if digest(record['raw_primitive_result']) != integ['raw_result_sha256'] or digest(body) != integ['record_sha256']:
        raise ValueError('integrity digest mismatch')
    _metadata_check(record['metadata'])
    raw = reconstruct_raw(record['raw_primitive_result'])
    if independent_counts(raw[0].data.c) != record['raw_counts_derived_independently']:
        raise ValueError('raw counts replay mismatch')
    if raw[0].data.c.num_shots != record['completed_shots']:
        raise ValueError('shot replay mismatch')
    if hashlib.sha256(record['metadata']['transpiled_circuit_qasm'].encode()).hexdigest() != record['qasm_sha256']:
        raise ValueError('QASM digest mismatch')
    return record
