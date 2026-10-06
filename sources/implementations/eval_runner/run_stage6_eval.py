"""Stage 6 frozen EVAL execution; fail-closed preflight, no tuning or hardware calls."""
from __future__ import annotations
import argparse, hashlib, itertools, json, math, statistics, sys, time
from pathlib import Path
import numpy as np
import qiskit, qiskit_aer
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

ROOT=Path(__file__).resolve().parents[2]
DEV=ROOT/'implementations/dev_profiler'
sys.path.insert(0,str(DEV))
from exact_reference import OPTIONS, compute_exact_classical_reference, decode_one_hot_bitstring_general, evaluate_assignment_general
from heuristic_profiler import run_single_heuristic_trial, compute_k_budget
from circuit_builder import build_dev_qaoa_circuit
from transpiler_profiler import load_frozen_target, transpile_dev_circuit

STAGE5='a93a8e1d5e96141554c689ff428a54a76cd50c45'
MANIFEST='3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f'
OUT=ROOT/'experiments/m2_stage6_eval'

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(canonical(x)).hexdigest()
def dump(name,evidence,results,extra=None):
    payload={'evidence_class':evidence,'policy_id':'GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV','stage5_commit':STAGE5,'instance_manifest_digest':MANIFEST,'execution_configuration':{'p':1,'gamma':0.7,'beta':0.3,'encoding':'ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER','transpiler_optimization_level':3,'seed_transpiler':20261001,'shots_per_seed':1024,'seeds':list(range(20261001,20261006)),'classical_budget':'K_budget(N) = min(16 * N^2, floor(0.25 * 4^N))'},'software':{'qiskit':qiskit.__version__,'qiskit_aer':qiskit_aer.__version__,'python':sys.version.split()[0]},'results':results}
    if extra:payload.update(extra)
    payload['backend_target_metadata']=({'target':'ibm_fez frozen Heron snapshot','target_digest':payload['target_digest']} if evidence=='TRANSPILED_RESOURCE' else {'target':'ideal AerSimulator','hardware_execution':False} if evidence=='IDEAL_SHOTS' else {'target':'none','hardware_execution':False})
    deterministic=json.loads(json.dumps(payload))
    def strip_telemetry(x):
        if isinstance(x,dict): return {k:strip_telemetry(v) for k,v in x.items() if 'wall_clock' not in k}
        if isinstance(x,list): return [strip_telemetry(v) for v in x]
        return x
    payload['deterministic_payload_sha256']=sha(strip_telemetry(deterministic))
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/name).write_text(json.dumps(payload,indent=2,sort_keys=True,allow_nan=False)+'\n')

def load():
    c=json.loads((ROOT/'QIT_M2_BENCHMARK_CONFIG.json').read_text()); m=json.loads((ROOT/'QIT_M2_INSTANCES.json').read_text())
    assert sha(m)==MANIFEST==c['instance_set_freeze']['manifest_digest_sha256']
    p=c['parameter_policy'];sh=c['ideal_shot_policy'];tr=c['transpiler_policy']['frozen']
    assert c['stage_5_status']=='COMPLETE / FROZEN' and p['policy_id']=='GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV'
    assert (p['p'],p['gamma'],p['beta'])==(1,0.7,0.3)
    assert c['encoding_baseline']['canonical_baseline']=='ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER'
    assert (tr['optimization_level'],tr['seed_transpiler'])==(3,20261001)
    assert (sh['shots_per_seed'],sh['seeds'])==(1024,list(range(20261001,20261006)))
    assert c['classical_heuristic_policy']['budget_formula']=='K_budget(N) = min(16 * N^2, floor(0.25 * 4^N))'
    selected={k:v for k,v in m['instances'].items() if v['set_classification']=='EVAL'}
    assert len(selected)==18 and all(k.startswith('SLOT-EVAL-') for k in selected)
    return dict(sorted(selected.items()))

def cost(inst):return {int(k):v for k,v in inst['assignment_cost_matrix'].items()}
def common(inst):return {'slot_id':inst['slot_id'],'accepted_instance_id':inst['accepted_instance_id'],'instance_digest':inst['instance_digest'],'N':inst['num_tasks'],'pressure_band':inst['pressure_band']}

def exact(insts):
    results={}
    for sid,inst in insts.items():
        x=compute_exact_classical_reference(inst['num_tasks'],cost(inst),inst['capacities'])
        assert (x['exact_optimum_cost'],x['exact_optimum_assignment'],x['optimum_degeneracy'],x['feasible_count'],x['feasible_fraction'])==(inst['exact_optimum_objective'],inst['exact_optimum_assignment'],inst['optimum_degeneracy'],inst['exact_feasible_count'],inst['exact_feasible_fraction']),sid
        results[sid]={**common(inst),'optimum_objective':x['exact_optimum_cost'],'optimum_assignment':x['exact_optimum_assignment'],'optimum_degeneracy':x['optimum_degeneracy'],'feasible_count':x['feasible_count'],'feasible_fraction':x['feasible_fraction'],'total_states':x['total_states'],'catalog_match':True}
        print('EXACT',sid,flush=True)
    dump('classical_exact.json','CLASSICAL_EXACT',results)

def heuristic(insts):
    results={}
    for sid,inst in insts.items():
        n=inst['num_tasks']; trials=[run_single_heuristic_trial(seed,n,cost(inst),inst['capacities'],inst['exact_optimum_objective']) for seed in range(20261001,20261006)]
        assert all(t['evaluations_used']==compute_k_budget(n) for t in trials)
        feasible=[t for t in trials if t['is_feasible']]
        results[sid]={**common(inst),'k_budget':compute_k_budget(n),'seeds':list(range(20261001,20261006)),'trials':trials,'best_objective':min((t['best_raw_cost'] for t in feasible),default=None),'best_objective_gap':min((t['objective_gap_from_exact'] for t in feasible),default=None),'mean_objective_gap':statistics.mean(t['objective_gap_from_exact'] for t in feasible) if feasible else None,'feasibility_rate':len(feasible)/5,'optimum_hit_rate':sum(t['reached_exact_optimum'] for t in trials)/5,'evaluations_consumed_total':sum(t['evaluations_used'] for t in trials),'diagnostic_k_star_values':[t['k_star_diagnostic'] for t in trials],'wall_clock_seconds_total_telemetry':sum(t['wall_clock_seconds_telemetry'] for t in trials)}
        print('HEURISTIC',sid,flush=True)
    dump('classical_heuristic.json','CLASSICAL_HEURISTIC',results)

def statevector(insts):
    results={}
    for sid,inst in insts.items():
        n=inst['num_tasks'];cc=cost(inst);qc=build_dev_qaoa_circuit(n,cc,inst['capacities'],0.7,0.3,include_measurement=False)
        sv=Statevector.from_instruction(qc.decompose()); amps=sv.data; norm=float(np.linalg.norm(amps)); valid=0.;feas=0.;opt=0.;weighted=0.; target=tuple(inst['exact_optimum_assignment'])
        for assignment in itertools.product(OPTIONS,repeat=n):
            index=sum(1<<(4*t+OPTIONS.index(a)) for t,a in enumerate(assignment))
            prob=float(abs(amps[index])**2);valid+=prob
            ev=evaluate_assignment_general(assignment,n,cc,inst['capacities'])
            if ev.is_feasible:
                feas+=prob;weighted+=prob*ev.raw_cost
                if assignment==target:opt+=prob
        assert abs(norm-1)<1e-8 and abs(valid-1)<1e-8 and 0<=opt<=feas+1e-8,sid
        results[sid]={**common(inst),'statevector_norm':norm,'p_valid':valid,'p_invalid':max(0.,norm**2-valid),'p_feasible':feas,'p_optimum':opt,'expected_feasible_objective':weighted/feas if feas else None,'uniform_p_optimum_reference':inst['optimum_degeneracy']/inst['exact_feasible_count'],'optimization_enrichment':opt*inst['exact_feasible_count']/inst['optimum_degeneracy'],'independent_one_hot_basis_states_checked':4**n}
        print('STATEVECTOR',sid,flush=True)
    dump('ideal_statevector.json','IDEAL_STATEVECTOR',results)

def shots(insts):
    results={}; sim=AerSimulator()
    for sid,inst in insts.items():
        n=inst['num_tasks'];cc=cost(inst);qc=build_dev_qaoa_circuit(n,cc,inst['capacities'],0.7,0.3,include_measurement=True).decompose(); trials=[];pooled_valid=pooled_feas=pooled_opt=0;weighted=0
        for seed in range(20261001,20261006):
            counts=sim.run(qc,shots=1024,seed_simulator=seed).result().get_counts()
            assert sum(counts.values())==1024
            valid=feas=opt=0;w=0
            for bitstr,num in counts.items():
                assignment=decode_one_hot_bitstring_general(bitstr,n)
                if assignment is None:continue
                valid+=num;ev=evaluate_assignment_general(assignment,n,cc,inst['capacities'])
                if ev.is_feasible:
                    feas+=num;w+=num*ev.raw_cost
                    if ev.raw_cost==inst['exact_optimum_objective']:opt+=num
            assert valid==1024 and opt<=feas<=valid
            trials.append({'seed':seed,'shots':1024,'counts':dict(sorted(counts.items())),'valid_count':valid,'feasible_count':feas,'optimum_count':opt,'p_feasible':feas/1024,'p_optimum':opt/1024,'expected_feasible_objective':w/feas if feas else None})
            pooled_valid+=valid;pooled_feas+=feas;pooled_opt+=opt;weighted+=w
        pf=[t['p_feasible'] for t in trials];po=[t['p_optimum'] for t in trials];oc=[t['optimum_count'] for t in trials]
        results[sid]={**common(inst),'shots_per_seed':1024,'seeds':list(range(20261001,20261006)),'total_shots':5120,'trials':trials,'pooled_p_valid':pooled_valid/5120,'pooled_p_feasible':pooled_feas/5120,'pooled_p_optimum':pooled_opt/5120,'p_feasible_mean':statistics.mean(pf),'p_feasible_std':statistics.stdev(pf),'p_optimum_mean':statistics.mean(po),'p_optimum_std':statistics.stdev(po),'optimum_count_range':[min(oc),max(oc)],'pooled_optimum_count':pooled_opt,'pooled_expected_feasible_objective':weighted/pooled_feas if pooled_feas else None,'zero_optimum_count_seed_count':sum(x==0 for x in oc)}
        print('SHOTS',sid,flush=True)
    dump('ideal_shots.json','IDEAL_SHOTS',results,{'simulator':'AerSimulator (ideal, default method)'})

def transpiled(insts):
    target,digest=load_frozen_target();results={}
    for sid,inst in insts.items():
        try:
            x=transpile_dev_circuit(inst,target,3,20261001,gamma=0.7,beta=0.3)
            assert x['optimization_level']==3 and x['seed_transpiler']==20261001
            results[sid]={**common(inst),**x,'swap_count':x['routed_operations'].get('swap',0),'compilation_success':True}
        except Exception as ex:
            results[sid]={**common(inst),'compilation_success':False,'error_type':type(ex).__name__,'error':str(ex)}
            dump('transpiled_resource.json','TRANSPILED_RESOURCE',results,{'target':'ibm_fez frozen Heron snapshot','target_digest':digest})
            raise
        print('TRANSPILED',sid,flush=True)
    dump('transpiled_resource.json','TRANSPILED_RESOURCE',results,{'target':'ibm_fez frozen Heron snapshot','target_digest':digest})

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['exact','heuristic','statevector','shots','transpiled']);args=parser.parse_args()
    insts=load();print('EXECUTED EVAL SET',len(insts),','.join(insts),flush=True)
    globals()[args.phase](insts)
