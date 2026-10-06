"""Offline, fail-closed PrimitiveResult capture and replay. No provider API."""
from __future__ import annotations
import base64,hashlib,json,os,tempfile
from collections import Counter
from pathlib import Path
import numpy as np
from qiskit.primitives import PrimitiveResult,PubResult
from qiskit.primitives.containers import BitArray,DataBin

REQUIRED=('job_id','backend_name','backend_version_metadata','execution_timestamp_utc','backend_properties_snapshot','calibration_timestamp','transpiled_circuit_qasm','physical_layout','execution_configuration','shot_count','parameter_policy_id','instance_id','instance_digest','software_runtime_versions')
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def _metadata_check(metadata):
 if not isinstance(metadata,dict):raise ValueError('metadata must be dict')
 missing=[k for k in REQUIRED if k not in metadata or metadata[k] in (None,'',{},[])]
 if missing:raise ValueError('missing mandatory execution-time provenance: '+','.join(missing))
 if metadata['shot_count']<=0:raise ValueError('invalid shot count')
 if metadata['execution_configuration'].get('shots_per_job')!=metadata['shot_count']:raise ValueError('shot configuration mismatch')
 props=metadata['backend_properties_snapshot']
 if props.get('last_update_date') and metadata['calibration_timestamp']!=props['last_update_date']:raise ValueError('calibration timestamp mismatch')
 if metadata['parameter_policy_id']!='GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV':raise ValueError('policy mismatch')
 if metadata['execution_configuration'].get('p')!=1 or (metadata['execution_configuration'].get('gamma'),metadata['execution_configuration'].get('beta'))!=(0.7,0.3):raise ValueError('frozen pair mismatch')
 if metadata['execution_configuration'].get('optimization_level')!=3 or metadata['execution_configuration'].get('seed_transpiler')!=20261001:raise ValueError('transpiler mismatch')
 if metadata['execution_configuration'].get('mitigation') not in (None,'none'):raise ValueError('mitigation prohibited')
 canonical(metadata)
def serialize_raw(result):
 if not isinstance(result,PrimitiveResult) or len(result)!=1:raise ValueError('expected one PrimitiveResult PUB')
 pubs=[]
 for pub in result:
  fields={}
  for name,val in pub.data.items():
   if not isinstance(val,BitArray):raise ValueError('non-BitArray result field: '+name)
   a=val.array
   fields[name]={'type':'BitArray','num_bits':val.num_bits,'shape':list(a.shape),'dtype':str(a.dtype),'array_base64':base64.b64encode(a.tobytes(order='C')).decode('ascii'),'num_shots':val.num_shots}
  if set(fields)!={'c'}:raise ValueError('expected one c-register BitArray')
  pubs.append({'data':fields,'metadata':pub.metadata})
 raw={'type':'PrimitiveResult','metadata':result.metadata,'pub_results':pubs}
 canonical(raw)
 return raw

def reconstruct_raw(raw):
 pubs=[]
 for pub in raw['pub_results']:
  fields={}
  for name,field in pub['data'].items():
   a=np.frombuffer(base64.b64decode(field['array_base64'],validate=True),dtype=np.dtype(field['dtype'])).copy().reshape(field['shape'])
   fields[name]=BitArray(a,field['num_bits'])
  pubs.append(PubResult(DataBin(**fields),metadata=pub['metadata']))
 return PrimitiveResult(pubs,metadata=raw['metadata'])

def independent_counts(bitarray):return dict(sorted(Counter(bitarray.get_bitstrings()).items()))
def make_record(result,metadata,evidence_class='REAL_QPU'):
 _metadata_check(metadata)
 if evidence_class not in ('REAL_QPU','LOCAL_PROVENANCE_FIXTURE'):raise ValueError('evidence class')
 if evidence_class=='REAL_QPU':
  manifest=json.loads((Path(__file__).resolve().parents[2]/'experiments/m2_stage7_readiness/measured_circuit_manifest.json').read_text())['results']
  matches=[x for x in manifest.values() if (x['accepted_instance_id'],x['instance_digest'])==(metadata['instance_id'],metadata['instance_digest'])]
  if len(matches)!=1 or metadata['backend_name']!='ibm_fez' or metadata['shot_count']!=1024:raise ValueError('hardware slot/backend/shot mismatch')
  expected=matches[0]
  if hashlib.sha256(metadata['transpiled_circuit_qasm'].encode()).hexdigest()!=expected['qasm_sha256']:raise ValueError('frozen QASM mismatch')
  if metadata['physical_layout'].get('measurement_physical_to_classical')!=expected['measurement_physical_to_classical']:raise ValueError('physical layout mismatch')
 raw=serialize_raw(result);bitarray=result[0].data.c
 if bitarray.num_shots!=metadata['shot_count']:raise ValueError('raw shot count mismatch')
 if bitarray.num_bits!=len(metadata['physical_layout']['measurement_physical_to_classical']):raise ValueError('raw bit width mismatch')
 counts=independent_counts(bitarray)
 if counts!=dict(sorted(bitarray.get_counts().items())):raise ValueError('independent counts mismatch')
 record={'schema':'qit-m2-real-qpu-provenance-v1','evidence_class':evidence_class,'hardware_evidence':evidence_class=='REAL_QPU','metadata':metadata,'raw_primitive_result':raw,'raw_counts_derived_independently':counts,'completed_shots':bitarray.num_shots,'qasm_sha256':hashlib.sha256(metadata['transpiled_circuit_qasm'].encode()).hexdigest()}
 record['integrity']={'raw_result_sha256':digest(raw),'record_sha256':digest(record)}
 return record

def persist_record(path,result,metadata,evidence_class='REAL_QPU'):
 record=make_record(result,metadata,evidence_class)
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():raise FileExistsError(path)
 fd,tmp=tempfile.mkstemp(prefix='.pending-',dir=path.parent)
 try:
  with os.fdopen(fd,'w') as f:
   json.dump(record,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
  os.link(tmp,path)
 finally:
  os.unlink(tmp)
 return record

def load_record(path):
 record=json.loads(Path(path).read_text())
 integ=record['integrity'];body={k:v for k,v in record.items() if k!='integrity'}
 if digest(record['raw_primitive_result'])!=integ['raw_result_sha256'] or digest(body)!=integ['record_sha256']:raise ValueError('integrity digest mismatch')
 _metadata_check(record['metadata'])
 raw=reconstruct_raw(record['raw_primitive_result'])
 if independent_counts(raw[0].data.c)!=record['raw_counts_derived_independently']:raise ValueError('raw counts replay mismatch')
 if raw[0].data.c.num_shots!=record['completed_shots']:raise ValueError('shot replay mismatch')
 if hashlib.sha256(record['metadata']['transpiled_circuit_qasm'].encode()).hexdigest()!=record['qasm_sha256']:raise ValueError('QASM digest mismatch')
 return record
