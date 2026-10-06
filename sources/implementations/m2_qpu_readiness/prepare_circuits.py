"""Build the two frozen measured ISA circuits from the stored Heron target. No job API."""
from __future__ import annotations
import hashlib,json,sys
from pathlib import Path
import qiskit
from qiskit import transpile,qasm2
from qiskit.circuit import ClassicalRegister
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'implementations/dev_profiler'))
from circuit_builder import build_dev_qaoa_circuit
from transpiler_profiler import load_frozen_target
SLOTS=('SLOT-EVAL-N3-MED-01','SLOT-EVAL-N4-MED-01')
OUT=ROOT/'experiments/m2_stage7_readiness/hardware_circuits'
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def prepare():
 m=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())['instances'];stage6=json.loads((ROOT/'experiments/m2_stage6_eval/transpiled_resource.json').read_text())['results'];target,digest=load_frozen_target();result={}
 for sid in SLOTS:
  i=m[sid];n=i['num_tasks'];qc=build_dev_qaoa_circuit(n,{int(k):v for k,v in i['assignment_cost_matrix'].items()},i['capacities'],0.7,0.3,include_measurement=False).decompose()
  routed=transpile(qc,target=target,optimization_level=3,seed_transpiler=20261001)
  final_indices=routed.layout.final_index_layout(filter_ancillas=True)
  assert len(final_indices)==4*n
  routed.add_register(ClassicalRegister(4*n,'c'))
  for logical,physical in enumerate(final_indices):routed.measure(physical,logical)
  ops=dict(routed.count_ops());active=sorted({routed.find_bit(q).index for inst in routed.data for q in inst.qubits});mapping=sorted((routed.find_bit(inst.qubits[0]).index,routed.find_bit(inst.clbits[0]).index) for inst in routed.data if inst.operation.name=='measure')
  assert len(mapping)==4*n and sorted(c for _,c in mapping)==list(range(4*n))
  assert ops.get('cz')==stage6[sid]['routed_cz_count'] and routed.depth(filter_function=lambda inst:len(inst.qubits)==2)==stage6[sid]['routed_two_qubit_depth']
  assert active==stage6[sid]['active_physical_qubits']
  assert set(ops)<={'cz','rz','sx','x','measure','id','delay'}
  qasm=qasm2.dumps(routed);name=sid.lower().replace('slot-eval-','')+'.qasm';OUT.mkdir(parents=True,exist_ok=True);(OUT/name).write_text(qasm)
  initial={str(qc.find_bit(q).index):physical for q,physical in routed.layout.initial_layout.get_virtual_bits().items() if q in qc.qubits}
  final_layout={str(logical):physical for logical,physical in enumerate(final_indices)}
  result[sid]={'slot_id':sid,'accepted_instance_id':i['accepted_instance_id'],'instance_digest':i['instance_digest'],'policy_id':'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV','p':1,'gamma':0.7,'beta':0.3,'optimization_level':3,'seed_transpiler':20261001,'target_backend':'ibm_fez','target_snapshot_digest':digest,'qasm_file':'hardware_circuits/'+name,'qasm_sha256':sha(qasm.encode()),'logical_qubits':4*n,'physical_circuit_qubits':routed.num_qubits,'active_physical_qubits':active,'initial_layout_logical_to_physical':initial,'final_layout':final_layout,'measurement_physical_to_classical':mapping,'routed_cz_count':ops.get('cz',0),'total_depth_with_measurement':routed.depth(),'two_qubit_depth':routed.depth(filter_function=lambda inst:len(inst.qubits)==2),'operations':ops,'transpilation_success':True,'qiskit_version':qiskit.__version__}
  print(sid,'CZ',ops.get('cz'),'depth',routed.depth(),'2Q',result[sid]['two_qubit_depth'],'qasm',result[sid]['qasm_sha256'],flush=True)
 payload={'evidence_class':'TRANSPILED_RESOURCE_READINESS','stage6_commit':'a59a4bcfea4f2deb021ff26ea22abc21728939f4','instance_manifest_digest':'3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f','results':result}
 payload['deterministic_payload_sha256']=sha(canonical(payload));(OUT.parent/'measured_circuit_manifest.json').write_text(json.dumps(payload,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':prepare()
