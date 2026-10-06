"""Bounded, sequential Stage 9 IBM Open-plan execution. No retry path."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import qiskit
import qiskit_ibm_runtime
from qiskit import qasm2
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

from provenance import load_record, persist_record

ROOT = Path(__file__).resolve().parents[2]
READY = ROOT / 'experiments/m2_stage7_readiness'
OUT = ROOT / 'experiments/m2_stage9_real_qpu'
CRN = 'crn:v1:bluemix:public:quantum-computing:us-east:a/a14fe2b6cd0c423fa668957631d0b8d1:305b2145-06a2-4e37-95e6-c6f6eda5b83a::'
SLOTS = ('SLOT-EVAL-N3-MED-01', 'SLOT-EVAL-N4-MED-01')


def now():
    return datetime.now(timezone.utc).isoformat()


def write_new(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(payload, stream, indent=2, sort_keys=True, default=str)
        stream.write('\n')
        stream.flush()


def account_check(service, remaining_jobs):
    account = service.active_account()
    instances = service.instances()
    usage = service.usage()
    matches = [i for i in instances if i.get('crn') == CRN]
    assert account.get('instance') == CRN and service.active_instance() == CRN
    assert len(matches) == 1
    instance = matches[0]
    assert instance.get('name') == 'open-instance'
    assert instance.get('plan') == 'open' and instance.get('pricing_type') == 'free'
    assert usage.get('instance_id') == CRN and not usage.get('usage_limit_reached')
    assert usage.get('usage_limit_seconds') == 600
    assert usage.get('usage_remaining_seconds', -1) >= remaining_jobs * 50
    backend = service.backend('ibm_fez')
    status = backend.status()
    assert status.operational and status.status_msg == 'active'
    assert backend.name == 'ibm_fez'
    return backend, {'timestamp_utc': now(), 'instance': instance, 'usage': usage,
                     'backend_status': {'operational': status.operational,
                                        'status_msg': status.status_msg,
                                        'backend_version': getattr(backend, 'backend_version', None)}}


def circuit_check(backend, entry):
    qasm = (READY / entry['qasm_file']).read_text()
    assert hashlib.sha256(qasm.encode()).hexdigest() == entry['qasm_sha256']
    circuit = qasm2.loads(qasm, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    assert circuit.num_qubits == entry['physical_circuit_qubits']
    assert circuit.num_clbits == entry['logical_qubits']
    assert circuit.depth() == entry['total_depth_with_measurement']
    assert circuit.depth(filter_function=lambda inst: len(inst.qubits) == 2) == entry['two_qubit_depth']
    assert circuit.count_ops().get('cz') == entry['routed_cz_count']
    active = sorted({circuit.find_bit(q).index for inst in circuit.data for q in inst.qubits})
    mapping = sorted([[circuit.find_bit(inst.qubits[0]).index,
                       circuit.find_bit(inst.clbits[0]).index] for inst in circuit.data
                      if inst.operation.name == 'measure'])
    assert active == entry['active_physical_qubits']
    assert mapping == entry['measurement_physical_to_classical']
    for inst in circuit.data:
        qargs = tuple(circuit.find_bit(q).index for q in inst.qubits)
        assert backend.target.instruction_supported(inst.operation.name, qargs)
    backend.check_faulty(circuit)
    return circuit, qasm


def compute_remaining_sequence(out_dir: Path = OUT) -> list[tuple[int, str, int]]:
    full_sequence = []
    idx = 1
    for sid in SLOTS:
        for repeat in range(1, 6):
            full_sequence.append((idx, sid, repeat))
            idx += 1
    submitted_prefixes = {s.name.replace('_submission.json', '') for s in out_dir.glob('*_submission.json')}
    return [
        (idx, sid, repeat) for idx, sid, repeat in full_sequence
        if f'{idx:02d}_{sid}_repeat_{repeat}' not in submitted_prefixes
    ]


def main():
    plan = json.loads((READY / 'readiness_plan.json').read_text())
    manifest = json.loads((READY / 'measured_circuit_manifest.json').read_text())
    assert plan['selected_slots'] == list(SLOTS)
    assert (plan['jobs_per_instance'], plan['shots_per_job'], plan['total_jobs']) == (5, 1024, 10)
    assert plan['failure_retry_policy'].startswith('no_automatic')
    assert manifest['deterministic_payload_sha256'] == plan['measured_circuit_manifest_digest']

    service = QiskitRuntimeService(instance=CRN)

    if not OUT.exists():
        backend, account = account_check(service, 10)
        circuits = {}
        for slot in SLOTS:
            circuits[slot] = circuit_check(backend, manifest['results'][slot])
        props = backend.properties().to_dict()
        assert props and props.get('last_update_date')
        write_new(OUT / 'stage8_approval.json', {'approval': 'STAGE_8_EXPLICIT_HUMAN_APPROVAL = APPROVED',
                                                 'source': 'human operator instruction for Stage 9',
                                                 'recorded_at_utc': now(), 'authorized_crn': CRN,
                                                 'constraint': 'Open/free instance only'})
        write_new(OUT / 'pre_dispatch_account.json', account)
        write_new(OUT / 'pre_dispatch_circuit_integrity.json', {
            'timestamp_utc': now(), 'backend': 'ibm_fez',
            'slots': {sid: {'qasm_sha256': manifest['results'][sid]['qasm_sha256'],
                            'measurement_physical_to_classical': manifest['results'][sid]['measurement_physical_to_classical'],
                            'live_isa_and_faulty_check': 'PASS'} for sid in SLOTS}})

    assert (OUT / 'stage8_approval.json').exists(), 'Stage 8 approval missing'
    assert (OUT / 'pre_dispatch_account.json').exists(), 'Pre-dispatch account observation missing'
    assert (OUT / 'pre_dispatch_circuit_integrity.json').exists(), 'Circuit integrity check missing'

    job1_sub_file = OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json'
    assert job1_sub_file.exists(), 'Historical job 1 submission file missing'
    job1_sub = json.loads(job1_sub_file.read_text())
    assert job1_sub['job_id'] == 'db2j7c42ljfc73d4ij4g'

    remaining = compute_remaining_sequence(OUT)
    if not remaining:
        print('All authorized jobs already completed; nothing to execute.', flush=True)
        return

    assert len(remaining) == 9, f'Expected exactly 9 remaining jobs, got {len(remaining)}: {remaining}'
    assert remaining[0] == (2, 'SLOT-EVAL-N3-MED-01', 2)
    assert remaining[-1] == (10, 'SLOT-EVAL-N4-MED-01', 5)

    backend, _ = account_check(service, len(remaining))

    for step_i, (idx, sid, repeat) in enumerate(remaining):
        backend, observation = account_check(service, len(remaining) - step_i)
        circuit, qasm = circuit_check(backend, manifest['results'][sid])
        properties = backend.properties().to_dict()
        assert properties and properties.get('last_update_date')
        prefix = f'{idx:02d}_{sid}_repeat_{repeat}'
        state_file = OUT / f'{prefix}_raw.capture_state'

        write_new(OUT / f'{prefix}_pre_dispatch.json', observation)
        sampler = SamplerV2(mode=backend, options={
            'max_execution_time': 50,
            'dynamical_decoupling': {'enable': False},
            'twirling': {'enable_gates': False, 'enable_measure': False},
        })
        job = sampler.run([circuit], shots=1024)
        job_id = job.job_id()
        write_new(OUT / f'{prefix}_submission.json', {
            'job_id': job_id, 'slot': sid, 'repeat': repeat,
            'submitted_at_utc': now(), 'account_observation_file': f'{prefix}_pre_dispatch.json',
            'shots': 1024, 'crn': CRN, 'qasm_sha256': manifest['results'][sid]['qasm_sha256']})
        print(f'SUBMITTED {prefix} {job_id}', flush=True)

        result = job.result()
        completed = now()
        state_file.write_text('JOB_COMPLETED_PROVIDER_SIDE\n')

        after_properties = backend.properties(refresh=True).to_dict()
        assert after_properties and after_properties.get('last_update_date')
        try:
            metrics = job.metrics()
        except Exception as exc:
            metrics = {'retrieval_error': repr(exc)}
        entry = manifest['results'][sid]
        metadata = {
            'job_id': job_id, 'backend_name': backend.name,
            'backend_version_metadata': {'backend_version': getattr(backend, 'backend_version', None),
                                         'runtime_job_metrics': metrics},
            'execution_timestamp_utc': completed,
            'backend_properties_snapshot': after_properties,
            'calibration_timestamp': after_properties['last_update_date'],
            'pre_dispatch_properties_snapshot': properties,
            'transpiled_circuit_qasm': qasm,
            'physical_layout': {'measurement_physical_to_classical': entry['measurement_physical_to_classical'],
                                'final_logical_to_physical': entry['final_layout'],
                                'active_physical_qubits': entry['active_physical_qubits']},
            'execution_configuration': {'p': 1, 'gamma': 0.7, 'beta': 0.3,
                                        'encoding': 'ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER',
                                        'optimization_level': 3, 'seed_transpiler': 20261001,
                                        'shots_per_job': 1024, 'max_execution_time_seconds': 50,
                                        'mitigation': 'none', 'dynamical_decoupling': False,
                                        'twirling_gates': False, 'twirling_measure': False},
            'shot_count': 1024, 'parameter_policy_id': 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV',
            'instance_id': entry['accepted_instance_id'], 'instance_digest': entry['instance_digest'],
            'software_runtime_versions': {'python': sys.version, 'qiskit': qiskit.__version__,
                                          'qiskit_ibm_runtime': qiskit_ibm_runtime.__version__},
            'selected_ibm_instance_crn': CRN,
            'free_plan_observation': observation['instance'],
            'free_quota_observation': observation['usage'],
        }
        path = OUT / f'{prefix}_raw.json'
        persist_record(path, result, metadata)
        assert state_file.read_text().strip() == 'PROVENANCE_PERSISTED_AND_VERIFIED'
        record = load_record(path)
        assert sum(record['raw_counts_derived_independently'].values()) == 1024
        print(f'PERSISTED {prefix} {job_id}', flush=True)

    _, post = account_check(service, 0)
    write_new(OUT / 'post_execution_account.json', post)
    print(f'COMPLETE {len(remaining)} jobs executed and verified successfully.', flush=True)


if __name__ == '__main__':
    main()
