"""Offline audit of frozen Stage 6 evidence; does not rerun the campaign."""
import hashlib,json,statistics,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'implementations/dev_profiler'))
from exact_reference import decode_one_hot_bitstring_general,evaluate_assignment_general
from heuristic_profiler import compute_k_budget
E=ROOT/'experiments/m2_stage6_eval'
NAMES={'classical_exact':'CLASSICAL_EXACT','classical_heuristic':'CLASSICAL_HEURISTIC','ideal_statevector':'IDEAL_STATEVECTOR','ideal_shots':'IDEAL_SHOTS','transpiled_resource':'TRANSPILED_RESOURCE'}

def artifact(name):return json.loads((E/(name+'.json')).read_text())
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def stripped(x):
 if isinstance(x,dict):return {k:stripped(v) for k,v in x.items() if 'wall_clock' not in k}
 if isinstance(x,list):return [stripped(v) for v in x]
 return x

def test_policy_selection_and_separation():
 c=json.loads((ROOT/'QIT_M2_BENCHMARK_CONFIG.json').read_text());p=c['parameter_policy'];s=c['ideal_shot_policy'];t=c['transpiler_policy']['frozen']
 assert (p['policy_id'],p['p'],p['gamma'],p['beta'])==('GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV',1,0.7,0.3)
 frozen=json.loads(subprocess.check_output(['git','show','a93a8e1d5e96141554c689ff428a54a76cd50c45:sources/QIT_M2_BENCHMARK_CONFIG.json'],cwd=ROOT.parent))
 for key in ('parameter_policy','transpiler_policy','ideal_shot_policy','classical_heuristic_policy','encoding_baseline','instance_set_freeze','quantum_operating_envelope'):
  assert c[key]==frozen[key],key
 assert not p['retuning_after_eval_unlock'] and p['selected_using']=='DEV_ONLY'
 assert (s['shots_per_seed'],s['seeds'],s['total_shots_per_eval_instance'])==(1024,list(range(20261001,20261006)),5120)
 assert (t['optimization_level'],t['seed_transpiler'])==(3,20261001)
 assert c['real_qpu_status']=='PROHIBITED'
 assert 'ibm_runtime' not in (ROOT/'implementations/eval_runner/run_stage6_eval.py').read_text().lower()
 manifest=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())
 assert hashlib.sha256(canonical(manifest)).hexdigest()=='3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f'
 selected={sid for sid,x in manifest['instances'].items() if x['set_classification']=='EVAL'}
 assert len(selected)==18
 for name,cls in NAMES.items():
  a=artifact(name); assert a['evidence_class']==cls and a['policy_id']==p['policy_id']
  assert a['stage5_commit']=='a93a8e1d5e96141554c689ff428a54a76cd50c45'
  assert set(a['results'])==selected
  assert hashlib.sha256(canonical(stripped({k:v for k,v in a.items() if k!='deterministic_payload_sha256'}))).hexdigest()==a['deterministic_payload_sha256']
  assert a['execution_configuration']['gamma']==p['gamma'] and a['execution_configuration']['beta']==p['beta']

def test_exact_and_heuristic():
 m=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())['instances']; ex=artifact('classical_exact')['results'];h=artifact('classical_heuristic')['results']
 for sid,x in ex.items():
  i=m[sid]; assert (x['optimum_objective'],x['optimum_assignment'],x['optimum_degeneracy'],x['feasible_fraction'])==(i['exact_optimum_objective'],i['exact_optimum_assignment'],i['optimum_degeneracy'],i['exact_feasible_fraction'])
  assert h[sid]['k_budget']==compute_k_budget(i['num_tasks'])
  assert h[sid]['seeds']==list(range(20261001,20261006))
  assert all(z['evaluations_used']==compute_k_budget(i['num_tasks']) for z in h[sid]['trials'])

def test_statevector_validity_and_shot_replay():
 m=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())['instances']; sv=artifact('ideal_statevector')['results'];shots=artifact('ideal_shots')['results']
 for sid,x in sv.items():
  assert abs(x['statevector_norm']-1)<1e-8 and abs(x['p_valid']-1)<1e-8
  assert x['independent_one_hot_basis_states_checked']==4**x['N']
  assert 0<=x['p_optimum']<=x['p_feasible']<=1+1e-8
  y=shots[sid];assert y['total_shots']==5120 and y['seeds']==list(range(20261001,20261006))
  pooled_opt=pooled_feas=pooled_valid=weighted=0
  for trial in y['trials']:
   assert trial['shots']==1024 and sum(trial['counts'].values())==1024
   valid=feas=opt=w=0
   i=m[sid];costs={int(k):v for k,v in i['assignment_cost_matrix'].items()}
   for bits,count in trial['counts'].items():
    assn=decode_one_hot_bitstring_general(bits,i['num_tasks'])
    if assn is None:continue
    valid+=count;ev=evaluate_assignment_general(assn,i['num_tasks'],costs,i['capacities'])
    if ev.is_feasible:
     feas+=count;w+=count*ev.raw_cost
     if ev.raw_cost==i['exact_optimum_objective']:opt+=count
   assert (valid,feas,opt)==(trial['valid_count'],trial['feasible_count'],trial['optimum_count'])
   pooled_valid+=valid;pooled_feas+=feas;pooled_opt+=opt;weighted+=w
  assert pooled_valid==5120 and y['pooled_optimum_count']==pooled_opt
  assert y['pooled_p_valid']==pooled_valid/5120 and y['pooled_p_feasible']==pooled_feas/5120
  assert y['pooled_expected_feasible_objective']==weighted/pooled_feas
  assert y['zero_optimum_count_seed_count']==sum(z['optimum_count']==0 for z in y['trials'])

def test_transpiler_invariance():
 d=artifact('transpiled_resource');assert d['target_digest']=='dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0'
 for x in d['results'].values():
  assert x['compilation_success'] and x['transpilation_success']
  assert (x['optimization_level'],x['seed_transpiler'])==(3,20261001)
  assert x['logical_qubits']==4*x['N'] and x['physical_qubit_count']==len(x['active_physical_qubits'])
  assert x['routed_operations']['cz']==x['routed_cz_count']


def test_generalization_analysis_integrity():
 a=artifact('generalization_analysis')
 assert a['evidence_class']=='CROSS_CLASS_DESCRIPTIVE_ANALYSIS'
 assert a['eval_slot_count']==18 and len(a['eval_slot_ids'])==18
 assert sum(g['count'] for g in a['by_N'].values())==18
 assert sum(g['count'] for g in a['by_pressure_band'].values())==18
 assert a['overall']['total_seed_trials']==90
 assert hashlib.sha256(canonical({k:v for k,v in a.items() if k!='deterministic_payload_sha256'})).hexdigest()==a['deterministic_payload_sha256']
