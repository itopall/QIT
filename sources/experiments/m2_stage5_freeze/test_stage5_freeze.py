"""Offline Stage 5 contract audit. Reads DEV evidence only; never loads EVAL payloads."""
import hashlib
import json
import statistics
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = 'a6915a240917a3cdd5a70669708cb99ad56894ec'
EV = ROOT / 'experiments/m2_stage4_dev'
CONFIG = ROOT / 'QIT_M2_BENCHMARK_CONFIG.json'
RANK = ROOT / 'experiments/m2_stage5_freeze/maximin_dev_ranking.json'
SLOTS = ['SLOT-DEV-N3-MED-01','SLOT-DEV-N3-MED-02','SLOT-DEV-N4-HIGH-01','SLOT-DEV-N4-MED-01']


def test_independent_maximin_all_25():
    data = json.loads((EV / 'statevector_parameter_landscape.json').read_text())
    assert sorted(data) == SLOTS
    recomputed = []
    for index in range(25):
        points = [data[s]['grid_results'][index] for s in SLOTS]
        assert all(p['grid_index'] == index for p in points)
        assert len({(p['gamma'],p['beta']) for p in points}) == 1
        recomputed.append((min(p['p_optimum'] for p in points),
                           statistics.mean(p['p_optimum'] for p in points),
                           statistics.mean(p['optimization_enrichment'] for p in points),
                           points[0]['gamma'],points[0]['beta'], index))
    recomputed.sort(key=lambda x: (-x[0],-x[1],-x[2],x[3],x[4]))
    saved = json.loads(RANK.read_text())
    assert len(recomputed) == len(saved['ranking']) == 25
    assert len({(x[3],x[4]) for x in recomputed}) == 25
    for i, (calc, recorded) in enumerate(zip(recomputed, saved['ranking']),1):
        assert (recorded['rank'],recorded['grid_index'],recorded['gamma'],recorded['beta']) == (i,calc[5],calc[3],calc[4])
        assert recorded['maximin_p_optimum'] == calc[0]
        assert recorded['mean_p_optimum'] == calc[1]
        assert recorded['mean_optimization_enrichment'] == calc[2]
    assert recomputed[0][3:5] == (0.7,0.3)
    assert recomputed[0][0] > recomputed[1][0]
    assert recomputed[1][3:5] == (0.7,0.1)
    assert next(i for i,x in enumerate(recomputed,1) if x[3:5] == (0.5,0.1)) == 4


def test_frozen_contract_and_firewall():
    c = json.loads(CONFIG.read_text())
    p = c['parameter_policy']; sh = c['ideal_shot_policy']; tr = c['transpiler_policy']['frozen']; e = c['stage_6_eval_execution_contract']
    assert (p['policy_id'],p['p'],p['gamma'],p['beta']) == ('GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV',1,0.7,0.3)
    assert p['selected_using'] == 'DEV_ONLY'
    assert not any(p[k] for k in ('eval_performance_observed','per_instance_eval_tuning','pressure_specific_eval_tuning','retuning_after_eval_unlock'))
    assert (tr['optimization_level'],tr['seed_transpiler']) == (3,20261001)
    assert sh['evidence_class'] == 'IDEAL_SHOTS' and sh['distinct_from'] == 'IDEAL_STATEVECTOR'
    assert sh['shots_per_seed'] == 1024 and sh['seeds'] == list(range(20261001,20261006))
    assert sh['total_shots_per_eval_instance'] == 5120
    assert c['classical_heuristic_policy']['budget_formula'] == 'K_budget(N) = min(16 * N^2, floor(0.25 * 4^N))'
    assert c['classical_heuristic_policy']['budgets_by_N'] == {'3':16,'4':64,'5':256,'6':576,'7':784,'8':1024}
    assert e['status'] in {'PENDING_NOT_EXECUTED', 'EXECUTED_FROZEN_CONTRACT'} and e['independent_decoding'] and e['independent_feasibility_validation']
    assert (e['gamma'],e['beta'],e['p'],e['shots_per_seed'],e['shot_seeds'],e['transpiler_optimization_level'],e['seed_transpiler']) == (p['gamma'],p['beta'],p['p'],sh['shots_per_seed'],sh['seeds'],tr['optimization_level'],tr['seed_transpiler'])
    assert e['encoding'] == c['encoding_baseline']['canonical_baseline']
    assert not e['eval_results_may_change_frozen_policies']
    assert c['eval_status'] in {'LOCKED_UNSEEN', 'EXECUTED_EVIDENCE_READY'}
    assert c['real_qpu_status'] == 'PROHIBITED'
    assert c['next_gate'] in {'STAGE_6_EVAL_UNLOCK_AND_SIMULATION_PENDING', 'STAGE_7_REAL_QPU_READINESS_PENDING', 'STAGE_8_EXPLICIT_HUMAN_APPROVAL_PENDING'}


def test_stage4_resource_evidence():
    d = json.loads((EV/'transpiler_policy_comparison.json').read_text())
    assert sorted(d) == SLOTS
    for slot in SLOTS:
        b = d[slot]['baseline_opt1']; a = d[slot]['candidate_opt3']
        assert a['transpilation_success'] and b['transpilation_success']
        assert (a['optimization_level'],a['seed_transpiler']) == (3,20261001)
        assert a['routed_cz_count'] < b['routed_cz_count']
        assert a['routed_two_qubit_depth'] < b['routed_two_qubit_depth']
        assert a['physical_qubit_count'] == a['logical_qubits'] == 4*d[slot]['num_tasks']
        assert a['routed_operations']['cz'] == a['routed_cz_count']


def test_frozen_sources_unchanged_from_authoritative_head():
    paths = [ROOT/'QIT_M2_INSTANCES.json',*EV.iterdir()]
    for path in paths:
        rel = path.relative_to(ROOT.parent).as_posix()
        original = subprocess.check_output(['git','show',f'{BASE}:{rel}'],cwd=ROOT.parent)
        assert hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(original).digest(), rel
    saved=json.loads(RANK.read_text())
    assert saved['source_stage4_landscape_sha256'] == hashlib.sha256((EV/'statevector_parameter_landscape.json').read_bytes()).hexdigest()


def test_fixed_opt3_semantics_on_frozen_dev_pair():
    """Check optimization pass on DEV logical circuits; routing witness remains future work."""
    import sys
    sys.path.insert(0, str(ROOT/'implementations/dev_profiler'))
    from firewall import load_dev_instances_firewalled
    from circuit_builder import build_dev_qaoa_circuit
    from qiskit import transpile
    from qiskit.quantum_info import Statevector
    for slot, inst in load_dev_instances_firewalled().items():
        assert slot in SLOTS
        circuit = build_dev_qaoa_circuit(
            num_tasks=inst['num_tasks'],
            costs={int(t): costs for t, costs in inst['assignment_cost_matrix'].items()},
            capacities=inst['capacities'],gamma=0.7,beta=0.3,
            p_cap=10.0,p_struct=0.0,include_measurement=False,
        ).decompose()
        compiled = transpile(circuit,basis_gates=['cz','sx','x','rz'],
                             optimization_level=3,seed_transpiler=20261001)
        assert Statevector.from_instruction(circuit).equiv(Statevector.from_instruction(compiled)), slot
