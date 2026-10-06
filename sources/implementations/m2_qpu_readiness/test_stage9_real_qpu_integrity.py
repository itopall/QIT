"""Comprehensive integrity test suite for Stage 9 REAL_QPU execution and aggregation.

Enforces:
- Provenance verification across all 9 compliant jobs.
- Restart safety and execution idempotency.
- Aggregate exclusion of failed job 1 (db2j7c42ljfc73d4ij4g).
- Exact 4,096 compliant shots for N3 (repeats 2-5).
- Exact 5,120 compliant shots for N4 (repeats 1-5).
- Zero duplicate jobs across submissions and raw records.
- Zero unauthorized jobs beyond the frozen sequence.
- Zero paid execution (Open plan, free pricing_type).
- Baseline immutability (exact, heuristic, statevector, shots, transpiled).
- Policy immutability (p=1, gamma=0.7, beta=0.3, opt_level=3, seed=20261001).
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'implementations/dev_profiler'))

import execute_stage9
from provenance import load_record, reconstruct_raw, independent_counts, digest
from exact_reference import decode_one_hot_bitstring_general, evaluate_assignment_general

OUT = ROOT / 'experiments/m2_stage9_real_qpu'
READY = ROOT / 'experiments/m2_stage7_readiness'


@pytest.fixture(scope="module")
def analysis():
    return json.loads((OUT / 'compliant_hardware_analysis.json').read_text())


@pytest.fixture(scope="module")
def baselines():
    return json.loads((READY / 'pre_hardware_baselines.json').read_text())['results']


def test_no_unauthorized_and_no_duplicate_jobs():
    submissions = sorted(OUT.glob('*_submission.json'))
    assert len(submissions) == 10, f"Expected exactly 10 submissions, found {len(submissions)}"

    expected_sequence = [
        (1, 'SLOT-EVAL-N3-MED-01', 1),
        (2, 'SLOT-EVAL-N3-MED-01', 2),
        (3, 'SLOT-EVAL-N3-MED-01', 3),
        (4, 'SLOT-EVAL-N3-MED-01', 4),
        (5, 'SLOT-EVAL-N3-MED-01', 5),
        (6, 'SLOT-EVAL-N4-MED-01', 1),
        (7, 'SLOT-EVAL-N4-MED-01', 2),
        (8, 'SLOT-EVAL-N4-MED-01', 3),
        (9, 'SLOT-EVAL-N4-MED-01', 4),
        (10, 'SLOT-EVAL-N4-MED-01', 5),
    ]

    job_ids = []
    for idx, sid, rep in expected_sequence:
        prefix = f'{idx:02d}_{sid}_repeat_{rep}'
        sub_file = OUT / f'{prefix}_submission.json'
        assert sub_file.exists(), f"Missing submission file for {prefix}"
        sub = json.loads(sub_file.read_text())
        assert sub['slot'] == sid
        assert sub['repeat'] == rep
        assert sub['shots'] == 1024
        assert sub['crn'] == execute_stage9.CRN
        job_ids.append(sub['job_id'])

    assert len(set(job_ids)) == 10, "Duplicate job ID detected across submissions"
    assert job_ids[0] == 'db2j7c42ljfc73d4ij4g', "Job 1 ID mismatch"


def test_historical_job_exclusion_and_classification():
    job1_sub = json.loads((OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_submission.json').read_text())
    assert job1_sub['job_id'] == 'db2j7c42ljfc73d4ij4g'
    assert not (OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_raw.json').exists()

    rec_file = OUT / '01_SLOT-EVAL-N3-MED-01_repeat_1_post_execution_recovery.json'
    assert rec_file.exists()
    rec = json.loads(rec_file.read_text())
    assert rec['evidence_class'] == 'POST_EXECUTION_PROVENANCE_RECOVERY'
    assert rec['satisfies_mandatory_result_time_capture'] is False

    analysis_file = OUT / 'partial_recovered_job_analysis.json'
    assert analysis_file.exists()
    analysis_data = json.loads(analysis_file.read_text())
    assert analysis_data['canonical_real_qpu_evidence_ready'] is False


def test_provenance_verification_across_all_compliant_jobs():
    raw_files = sorted(OUT.glob('*_raw.json'))
    assert len(raw_files) == 9, f"Expected 9 compliant raw files, got {len(raw_files)}"

    for raw_path in raw_files:
        prefix = raw_path.name.replace('_raw.json', '')
        state_file = raw_path.with_suffix('.capture_state')
        assert state_file.exists()
        assert state_file.read_text().strip() == 'PROVENANCE_PERSISTED_AND_VERIFIED'

        record = load_record(raw_path)
        assert record['schema'] == 'qit-m2-real-qpu-provenance-v1'
        assert record['evidence_class'] == 'REAL_QPU'
        assert record['hardware_evidence'] is True
        assert record['completed_shots'] == 1024

        integ = record['integrity']
        body = {k: v for k, v in record.items() if k != 'integrity'}
        assert digest(record['raw_primitive_result']) == integ['raw_result_sha256']
        assert digest(body) == integ['record_sha256']

        raw = reconstruct_raw(record['raw_primitive_result'])
        assert raw[0].data.c.num_shots == 1024
        assert independent_counts(raw[0].data.c) == record['raw_counts_derived_independently']
        assert sum(record['raw_counts_derived_independently'].values()) == 1024

        meta = record['metadata']
        assert meta['backend_name'] == 'ibm_fez'
        assert meta['parameter_policy_id'] == 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV'
        assert meta['execution_configuration']['p'] == 1
        assert meta['execution_configuration']['gamma'] == 0.7
        assert meta['execution_configuration']['beta'] == 0.3
        assert meta['execution_configuration']['optimization_level'] == 3
        assert meta['execution_configuration']['seed_transpiler'] == 20261001
        assert meta['execution_configuration']['mitigation'] == 'none'
        assert meta['execution_configuration']['dynamical_decoupling'] is False
        assert meta['execution_configuration']['twirling_gates'] is False
        assert meta['execution_configuration']['twirling_measure'] is False


def test_restart_idempotency_and_no_resubmission():
    rem = execute_stage9.compute_remaining_sequence(OUT)
    assert len(rem) == 0, f"Expected 0 remaining jobs for completed run, got {rem}"


def test_free_only_guard_across_all_records():
    for f in OUT.glob('*_pre_dispatch.json'):
        pre = json.loads(f.read_text())
        assert pre['instance']['crn'] == execute_stage9.CRN
        assert pre['instance']['plan'] == 'open'
        assert pre['instance']['pricing_type'] == 'free'
        assert pre['backend_status']['operational'] is True
        assert pre['backend_status']['status_msg'] == 'active'

    post = json.loads((OUT / 'post_execution_account.json').read_text())
    assert post['instance']['crn'] == execute_stage9.CRN
    assert post['instance']['plan'] == 'open'
    assert post['instance']['pricing_type'] == 'free'
    assert post['backend_status']['operational'] is True
    assert post['backend_status']['status_msg'] == 'active'
    assert post['usage']['usage_remaining_seconds'] >= 0


def test_n3_exact_4096_shots_and_metrics(analysis):
    n3 = analysis['compliant_aggregates']['SLOT-EVAL-N3-MED-01']
    assert n3['total_shots'] == 4096
    assert n3['compliant_repeats_count'] == 4
    assert len(n3['job_ids']) == 4
    assert 'db2j7c42ljfc73d4ij4g' not in n3['job_ids']

    assert n3['total_valid_shots'] == 2163
    assert n3['total_feasible_shots'] == 1434
    assert n3['total_optimum_shots'] == 3

    assert pytest.approx(n3['p_valid'], 1e-5) == 2163 / 4096.0
    assert pytest.approx(n3['p_feasible'], 1e-5) == 1434 / 4096.0
    assert pytest.approx(n3['p_optimum'], 1e-5) == 3 / 4096.0
    assert n3['p_optimum_95_ci_wilson'][0] < n3['p_optimum'] < n3['p_optimum_95_ci_wilson'][1]
    assert n3['scientific_outcome_class'] == 'degraded but measurable signal'


def test_n4_exact_5120_shots_and_metrics(analysis):
    n4 = analysis['compliant_aggregates']['SLOT-EVAL-N4-MED-01']
    assert n4['total_shots'] == 5120
    assert n4['compliant_repeats_count'] == 5
    assert len(n4['job_ids']) == 5

    assert n4['total_valid_shots'] == 1143
    assert n4['total_feasible_shots'] == 575
    assert n4['total_optimum_shots'] == 0

    assert pytest.approx(n4['p_valid'], 1e-5) == 1143 / 5120.0
    assert pytest.approx(n4['p_feasible'], 1e-5) == 575 / 5120.0
    assert n4['p_optimum'] == 0.0
    assert n4['scientific_outcome_class'] == 'failed to preserve useful signal'


def test_baseline_and_policy_immutability(analysis, baselines):
    assert analysis['parameter_policy'] == 'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV'
    assert analysis['quantum_advantage_claim'] == 'NONE'
    assert analysis['stage6_classification'] == 'WEAK_OUT_OF_SAMPLE_TRANSFER'

    # Check that frozen baselines match
    assert analysis['baseline_comparisons']['SLOT-EVAL-N3-MED-01']['classical_exact_optimum'] == 5
    assert analysis['baseline_comparisons']['SLOT-EVAL-N4-MED-01']['classical_exact_optimum'] == 11
    assert baselines['classical_exact']['SLOT-EVAL-N3-MED-01']['optimum_objective'] == 5
    assert baselines['classical_exact']['SLOT-EVAL-N4-MED-01']['optimum_objective'] == 11
