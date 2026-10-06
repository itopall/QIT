"""Offline audit of the stopped, noncanonical Stage 9 attempt."""
import base64
import json
import sys
from pathlib import Path

import numpy as np
from qiskit.primitives.containers import BitArray

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'implementations/dev_profiler'))
from provenance import digest, independent_counts
from exact_reference import decode_one_hot_bitstring_general, evaluate_assignment_general

OUT = ROOT / 'experiments/m2_stage9_real_qpu'
READY = ROOT / 'experiments/m2_stage7_readiness'


def read(name):
    return json.loads((OUT / name).read_text())


def test_only_authorized_submission_and_free_account():
    sub1_path = OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json'
    assert sub1_path.exists()
    sub = json.loads(sub1_path.read_text())
    assert sub['slot'] == 'SLOT-EVAL-N3-MED-01' and sub['repeat'] == 1
    assert sub['shots'] == 1024 and sub['job_id'] == 'db2j7c42ljfc73d4ij4g'
    before = read('pre_dispatch_account.json')
    after = read('post_stop_account.json')
    assert sub['crn'] == before['instance']['crn'] == after['active_instance']
    assert before['instance']['name'] == 'open-instance'
    assert before['instance']['plan'] == after['instances'][0]['plan'] == 'open'
    assert before['instance']['pricing_type'] == after['instances'][0]['pricing_type'] == 'free'
    assert before['usage']['usage_consumed_seconds'] == 24
    assert after['usage']['usage_consumed_seconds'] == 26
    assert after['usage']['usage_remaining_seconds'] == 574
    assert read('stage8_approval.json')['approval'] == 'STAGE_8_EXPLICIT_HUMAN_APPROVAL = APPROVED'
    assert not (OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_raw.json').exists()


def test_recovered_raw_replay_and_instance_circuit_correlation():
    recovery = read('01_SLOT-EVAL-N3-MED-01_repeat_1_post_execution_recovery.json')
    saved_digest = recovery.pop('payload_sha256')
    assert digest(recovery) == saved_digest
    assert recovery['evidence_class'] == 'POST_EXECUTION_PROVENANCE_RECOVERY'
    assert recovery['satisfies_mandatory_result_time_capture'] is False
    raw = recovery['raw_primitive_result_recovered']['bitarray_c']
    array = np.frombuffer(base64.b64decode(raw['array_base64'], validate=True),
                          dtype=np.dtype(raw['dtype'])).copy().reshape(raw['shape'])
    bits = BitArray(array, raw['num_bits'])
    assert bits.num_shots == 1024
    assert independent_counts(bits) == recovery['raw_counts_derived_independently']
    assert sum(recovery['raw_counts_derived_independently'].values()) == 1024
    manifest = json.loads((READY / 'measured_circuit_manifest.json').read_text())['results'][recovery['slot']]
    instance = json.loads((ROOT / 'QIT_M2_INSTANCES.json').read_text())['instances'][recovery['slot']]
    assert recovery['qasm_sha256'] == manifest['qasm_sha256']
    assert recovery['job_id'] == read('01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json')['job_id']
    assert instance['instance_digest'] == manifest['instance_digest']
    assert raw['num_bits'] == instance['logical_qubit_count']
    assert sorted(c for _, c in manifest['measurement_physical_to_classical']) == list(range(raw['num_bits']))
    costs = {int(k): v for k, v in instance['assignment_cost_matrix'].items()}
    valid = feasible = optimum = weighted = 0
    for bitstring, count in recovery['raw_counts_derived_independently'].items():
        assignment = decode_one_hot_bitstring_general(bitstring, instance['num_tasks'])
        if assignment is None:
            continue
        valid += count
        evaluation = evaluate_assignment_general(assignment, instance['num_tasks'], costs, instance['capacities'])
        if evaluation.is_feasible:
            feasible += count
            weighted += count * evaluation.raw_cost
            if evaluation.raw_cost == instance['exact_optimum_objective']:
                optimum += count
    analysis = read('partial_recovered_job_analysis.json')
    assert (valid, feasible, optimum) == (545, 359, 2)
    assert (analysis['valid_count'], analysis['feasible_count'], analysis['optimum_count']) == (valid, feasible, optimum)
    assert analysis['expected_feasible_objective'] == weighted / feasible
    assert analysis['canonical_real_qpu_evidence_ready'] is False


def test_frozen_policy_and_no_mitigation_or_cherry_picking():
    plan = json.loads((READY / 'readiness_plan.json').read_text())
    assert plan['selected_slots'] == ['SLOT-EVAL-N3-MED-01', 'SLOT-EVAL-N4-MED-01']
    assert plan['policy_id'] == 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV'
    assert plan['options']['mitigation'] == 'none'
    assert plan['options']['twirling_gates'] is False
    assert plan['options']['twirling_measure'] is False
    assert plan['options']['dynamical_decoupling'] is False
    source = (ROOT / 'implementations/m2_qpu_readiness/execute_stage9.py').read_text()
    assert "'p': 1, 'gamma': 0.7, 'beta': 0.3" in source
    assert "'optimization_level': 3, 'seed_transpiler': 20261001" in source
    submissions = sorted(OUT.glob('*_submission.json'))
    assert len(submissions) == 10
    # Exactly 10 unique submissions (1 historical + 9 compliant)
    job_ids = {json.loads(s.read_text())['job_id'] for s in submissions}
    assert len(job_ids) == 10
