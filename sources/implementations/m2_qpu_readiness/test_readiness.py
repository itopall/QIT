"""Stage 7 offline readiness checks: no provider submission or paid shots."""
import copy,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import pytest,qiskit,qiskit_ibm_runtime
from qiskit.primitives import PrimitiveResult,PubResult
from qiskit.primitives.containers import BitArray,DataBin
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from provenance import persist_record,load_record,make_record,digest,REQUIRED
OUT=ROOT/'experiments/m2_stage7_readiness'
SLOTS=('SLOT-EVAL-N3-MED-01','SLOT-EVAL-N4-MED-01')
def fixtures():
 manifest=json.loads((OUT/'measured_circuit_manifest.json').read_text())['results'];x=manifest[SLOTS[0]]
 samples=[format(292,'012b'),format(273,'012b'),format(0,'012b'),format(292,'012b')]
 primitive=PrimitiveResult([PubResult(DataBin(c=BitArray.from_samples(samples,num_bits=12)),metadata={'fixture':'local'})],metadata={'fixture_schema':'sampler-v2-compatible'})
 meta={'job_id':'LOCAL-FIXTURE-ONLY','backend_name':'LOCAL_SYNTHETIC','backend_version_metadata':{'version':'fixture'},'execution_timestamp_utc':'2000-01-01T00:00:00Z','backend_properties_snapshot':{'last_update_date':'2000-01-01T00:00:00Z','fixture':True},'calibration_timestamp':'2000-01-01T00:00:00Z','transpiled_circuit_qasm':(OUT/x['qasm_file']).read_text(),'physical_layout':{'measurement_physical_to_classical':x['measurement_physical_to_classical'],'final_logical_to_physical':x['final_layout']},'execution_configuration':{'p':1,'gamma':0.7,'beta':0.3,'optimization_level':3,'seed_transpiler':20261001,'shots_per_job':4,'mitigation':None},'shot_count':4,'parameter_policy_id':'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV','instance_id':x['accepted_instance_id'],'instance_digest':x['instance_digest'],'software_runtime_versions':{'qiskit':qiskit.__version__,'qiskit_ibm_runtime':qiskit_ibm_runtime.__version__}}
 return primitive,meta

def test_frozen_slots_and_policy():
 c=json.loads((ROOT/'QIT_M2_BENCHMARK_CONFIG.json').read_text());m=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())['instances'];layout=json.loads((OUT/'measured_circuit_manifest.json').read_text())['results'];base=json.loads((OUT/'pre_hardware_baselines.json').read_text())
 assert set(layout)==set(SLOTS)==set(base['slot_ids'])
 expected={'SLOT-EVAL-N3-MED-01':('ra_n3_medium_s20271021','d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df'),'SLOT-EVAL-N4-MED-01':('ra_n4_medium_s20271021','3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301')}
 for sid in SLOTS:
  assert (m[sid]['accepted_instance_id'],m[sid]['instance_digest'])==expected[sid]
  assert (layout[sid]['accepted_instance_id'],layout[sid]['instance_digest'])==expected[sid]
  assert layout[sid]['transpilation_success'] and (layout[sid]['p'],layout[sid]['gamma'],layout[sid]['beta'])==(1,0.7,0.3)
  assert (layout[sid]['optimization_level'],layout[sid]['seed_transpiler'])==(3,20261001)
  assert hashlib.sha256((OUT/layout[sid]['qasm_file']).read_bytes()).hexdigest()==layout[sid]['qasm_sha256']
  assert layout[sid]['routed_cz_count']==base['results']['transpiled_resource'][sid]['routed_cz_count']
  assert layout[sid]['two_qubit_depth']==base['results']['transpiled_resource'][sid]['routed_two_qubit_depth']
 assert c['real_qpu_status']=='PROHIBITED'
 frozen=json.loads(subprocess.check_output(['git','show','a93a8e1d5e96141554c689ff428a54a76cd50c45:sources/QIT_M2_BENCHMARK_CONFIG.json'],cwd=ROOT.parent))
 for key in ('parameter_policy','transpiler_policy','ideal_shot_policy','classical_heuristic_policy','encoding_baseline'):assert c[key]==frozen[key]

def test_stage6_baseline_immutability():
 base=json.loads((OUT/'pre_hardware_baselines.json').read_text());assert set(base['slot_ids'])==set(SLOTS)
 for name,source in base['source_artifacts'].items():
  p=ROOT.parent/source['source_path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==source['source_file_sha256']
  current=json.loads(p.read_text())['results']
  assert base['results'][name]=={sid:current[sid] for sid in SLOTS}

def test_provenance_round_trip_and_fail_closed():
 result,metadata=fixtures()
 with tempfile.TemporaryDirectory() as td:
  target=Path(td)/'job.json';persist_record(target,result,metadata,'LOCAL_PROVENANCE_FIXTURE');r=load_record(target)
  assert r['hardware_evidence'] is False and r['completed_shots']==4
  assert r['raw_counts_derived_independently'][format(292,'012b')]==2
  assert r['raw_primitive_result']['pub_results'][0]['data']['c']['num_bits']==12
  damaged=json.loads(target.read_text());damaged['raw_counts_derived_independently']={};target.write_text(json.dumps(damaged))
  with pytest.raises(ValueError,match='integrity'):load_record(target)
  missing=copy.deepcopy(metadata);missing.pop('backend_properties_snapshot')
  blocked=Path(td)/'blocked.json'
  with pytest.raises(ValueError,match='mandatory'):persist_record(blocked,result,missing,'LOCAL_PROVENANCE_FIXTURE')
  assert not blocked.exists()
  for field in REQUIRED:
   absent=copy.deepcopy(metadata);absent.pop(field)
   with pytest.raises(ValueError,match='mandatory'):persist_record(blocked,result,absent,'LOCAL_PROVENANCE_FIXTURE')
   assert not blocked.exists()
  wrong=copy.deepcopy(metadata);wrong['execution_configuration']['gamma']=0.5
  with pytest.raises(ValueError,match='frozen pair'):persist_record(blocked,result,wrong,'LOCAL_PROVENANCE_FIXTURE')
  assert not blocked.exists()

def test_no_submission_interface():
 for file in ('prepare_circuits.py','provenance.py'):
  source=(Path(__file__).resolve().parent/file).read_text()
  assert 'sampler.run(' not in source.lower() and 'job.submit(' not in source.lower()
 assert (OUT/'fixture_provenance.json').exists()
 r=load_record(OUT/'fixture_provenance.json');assert r['evidence_class']=='LOCAL_PROVENANCE_FIXTURE' and not r['hardware_evidence']


def test_readiness_manifest_and_live_observation():
 plan=json.loads((OUT/'readiness_plan.json').read_text());live=json.loads((OUT/'live_backend_readiness.json').read_text());circuits=json.loads((OUT/'measured_circuit_manifest.json').read_text())
 assert plan['execution_authorization']=='REAL_QPU_EXECUTION_NOT_AUTHORIZED'
 assert (plan['total_jobs'],plan['shots_per_job'],plan['total_hardware_shots'])==(10,1024,10240)
 assert plan['selected_slots']==list(SLOTS) and not plan['options']['postselection']
 assert plan['baseline_bundle_digest']==json.loads((OUT/'pre_hardware_baselines.json').read_text())['deterministic_payload_sha256']
 assert plan['measured_circuit_manifest_digest']==circuits['deterministic_payload_sha256']
 assert live['backend_name']=='ibm_fez' and live['num_qubits']==156 and live['operational']
 assert {'cz','rz','sx','x','measure'}.issubset(set(live['target_operations']))
 for sid in SLOTS:
  assert live['circuits'][sid]['live_isa_check']=='PASS'
  assert live['circuits'][sid]['live_faulty_qubit_check']=='PASS'
