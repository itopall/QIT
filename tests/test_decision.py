"""Local deterministic decision support acceptance."""
import copy
from dataclasses import replace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.decision import analyze, compare_solvers, scenario, solve_and_analyze
from qit_solver.exceptions import SolutionValidationError
from qit_solver.model import parse_problem_dict
from qit_solver.service import solve

RA = {'problem_id':'decision-ra','problem_type':'constrained_resource_allocation','tasks':['T1','T2','T3'],
      'resources':['R1','R2'],'capacities':{'R1':2,'R2':2},'drop_enabled':False,
      'cost_matrix':{'T1':{'R1':1,'R2':5},'T2':{'R1':4,'R2':1},'T3':{'R1':2,'R2':3}}}
SCH = {'problem_id':'decision-sch','problem_type':'parallel_machine_scheduling','jobs':['J1','J2','J3'],
       'machines':['M1','M2'],'processing_times':{'J1':{'M1':2,'M2':4},'J2':{'M1':3,'M2':2},'J3':{'M1':1,'M2':5}}}


def test_ra_decomposition_utilization_and_optimality():
    p=parse_problem_dict(RA)
    a=solve_and_analyze(p)['analysis']
    assert sum(x['cost'] for x in a['metrics']['assignments'])==a['objective_value']==4
    assert a['metrics']['resources']==[
        {'resource':'R1','used':2,'capacity':2,'remaining':0,'utilization_percent':100.0,'binding':True},
        {'resource':'R2','used':1,'capacity':2,'remaining':1,'utilization_percent':50.0,'binding':False}]
    assert a['optimality_status']=='PROVEN_MODEL_OPTIMUM'
    assert 'optimaldir' in a['summary'][-1]
    heuristic=solve_and_analyze(p,'classical_heuristic')['analysis']
    assert heuristic['optimality_status']=='NOT_PROVEN'
    assert 'kanıtlanmamıştır' in heuristic['summary'][-1]
    with pytest.raises(SolutionValidationError):
        analyze(p, {'validation_status':'VALID'})
    with pytest.raises(SolutionValidationError):
        analyze(p, replace(solve(p), recalculated_objective=999))


def test_dropped_tasks_and_penalties():
    raw=copy.deepcopy(RA);raw['drop_enabled']=True;raw['drop_penalties']={t:10 for t in raw['tasks']}
    raw['capacities']={'R1':1,'R2':1}
    a=solve_and_analyze(parse_problem_dict(raw))['analysis']
    assert len(a['metrics']['dropped_tasks'])==1
    assert a['metrics']['dropped_tasks'][0]['cost']==10
    assert sum(a['metrics']['cost_terms'])==a['objective_value']


def test_schedule_sequence_busy_idle_and_proof():
    a=solve_and_analyze(parse_problem_dict(SCH))['analysis']
    m=a['metrics']
    assert m['makespan']==a['objective_value']
    for machine in m['machines']:
        assert machine['sequence']==sorted(machine['sequence'],key=lambda x:(x['start'],x['finish'],x['job']))
        assert machine['busy_time']==sum(x['duration'] for x in machine['sequence'])
        assert machine['busy_time']+machine['idle_time']==m['makespan']
        assert machine['utilization_percent']==round(100*machine['busy_time']/m['makespan'],1)
    assert a['optimality_status']=='PROVEN_MODEL_OPTIMUM'
    assert solve_and_analyze(parse_problem_dict(SCH),'classical_heuristic')['analysis']['optimality_status']=='NOT_PROVEN'


def test_comparison_gap_tie_safety_and_failure_isolation():
    p=parse_problem_dict(RA);c=compare_solvers(p)
    assert [x['solver'] for x in c['rows']]==['exact_reference','classical_heuristic']
    assert not c['quantum_included']
    assert c['best_valid_objective']==min(x['objective'] for x in c['rows'] if x['valid'])
    assert all(x['gap']==x['objective']-c['best_valid_objective'] for x in c['rows'] if x['valid'])
    zero=copy.deepcopy(RA)
    for row in zero['cost_matrix'].values():
        for key in row:row[key]=0
    z=compare_solvers(parse_problem_dict(zero))
    assert z['winner_solver']=='exact_reference' and all(x['gap_percent'] is None for x in z['rows'])
    large=copy.deepcopy(RA);large['tasks']=[f'T{i}' for i in range(18)]
    large['cost_matrix']={t:{'R1':1,'R2':2} for t in large['tasks']}
    large['capacities']={'R1':18,'R2':18}
    safe=compare_solvers(parse_problem_dict(large))
    assert safe['rows'][0]['solver']=='classical_heuristic'
    assert any(x['solver']=='exact_reference' and x['status'].startswith('SKIPPED') for x in safe['rows'])
    with patch('qit_solver.adapter.ExactReferenceAdapter.solve',side_effect=RuntimeError('failed')):
        failed=compare_solvers(p)
    assert any(x['solver']=='exact_reference' and not x['valid'] for x in failed['rows'])
    assert any(x['solver']=='classical_heuristic' and x['valid'] for x in failed['rows'])


def test_classical_worse_than_exact_gap():
    raw={'problem_id':'gap','problem_type':'constrained_resource_allocation',
         'tasks':['A','B','C','D','E'],'resources':['R1','R2','R3'],
         'capacities':{'R1':2,'R2':2,'R3':1},'drop_enabled':False,
         'cost_matrix':{'A':{'R1':2,'R2':9,'R3':9},'B':{'R1':6,'R2':4,'R3':8},
                        'C':{'R1':2,'R2':9,'R3':2},'D':{'R1':2,'R2':7,'R3':9},
                        'E':{'R1':4,'R2':3,'R3':2}}}
    comparison=compare_solvers(parse_problem_dict(raw))
    assert comparison['best_valid_objective']==13
    assert [(x['solver'],x['objective'],x['gap']) for x in comparison['rows']]==[
        ('exact_reference',13,0),('classical_heuristic',17,4)]


def test_ra_scenarios_integrity_and_infeasibility():
    p=parse_problem_dict(RA);original=copy.deepcopy(p.to_dict())
    changed=scenario(p,{'type':'capacity','resource':'R1','capacity':1})
    assert changed['baseline']['analysis']['objective_value']==4
    assert changed['impact']['feasible']
    assert changed['impact']['delta']==changed['impact']['objective_after']-4
    assert changed['impact']['changed_decisions']
    assert changed['scenario']['analysis']['validation_status']=='VALID'
    assert changed['scenario']['problem']['capacities']['R1']==1
    same=scenario(p,{'type':'capacity','resource':'R1','capacity':2})
    assert same['impact']['delta']==0 and same['impact']['direction']=='unchanged'
    impossible=scenario(p,{'type':'capacity','resource':'R1','capacity':0})
    assert not impossible['impact']['feasible']
    assert p.to_dict()==original


def test_schedule_scenarios_and_infeasibility():
    p=parse_problem_dict(SCH);original=copy.deepcopy(p.to_dict())
    changed=scenario(p,{'type':'machine_unavailable','machine':'M1'})
    assert changed['impact']['feasible']
    assert changed['impact']['delta']==changed['impact']['objective_after']-changed['impact']['objective_before']
    assert changed['impact']['changed_decisions']
    assert changed['scenario']['analysis']['validation_status']=='VALID'
    single=copy.deepcopy(SCH);single['machines']=['M1']
    single['processing_times']={j:{'M1':row['M1']} for j,row in single['processing_times'].items()}
    impossible=scenario(parse_problem_dict(single),{'type':'machine_unavailable','machine':'M1'})
    assert not impossible['impact']['feasible'] and impossible['scenario'] is None
    assert p.to_dict()==original


def test_decision_api():
    with TestClient(app, base_url='http://127.0.0.1') as client:
        for raw in (RA,SCH):
            response=client.post('/v1/decision/solve',json={'problem':raw})
            assert response.status_code==200,response.text
            assert response.json()['analysis']['validation_status']=='VALID'
            assert client.post('/v1/decision/compare',json={'problem':raw}).status_code==200
        result=client.post('/v1/decision/scenario',json={'problem':RA,'operation':{'type':'capacity','resource':'R1','capacity':1}})
        assert result.status_code==200 and result.json()['impact']['feasible']


def test_decision_browser_local_http():
    import os
    import socket
    import subprocess
    import sys
    import time
    from pathlib import Path
    import httpx
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=Path('/usr/bin/google-chrome')
    if not chrome.exists():pytest.skip('local Chrome unavailable')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'}
    server=subprocess.Popen([sys.executable,'-m','qit_solver','web','--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=Path(__file__).resolve().parents[1])
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/',timeout=.5).raise_for_status();break
            except (httpx.ConnectError,httpx.ReadTimeout):time.sleep(.05)
        else:pytest.fail('local server failed')
        with playwright.sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(chrome),headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':390,'height':844},accept_downloads=True)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{port}/')
            for family in ('constrained_resource_allocation','parallel_machine_scheduling'):
                page.locator('#family').select_option(family)
                page.locator('#example').click();page.locator('#validate').click()
                page.wait_for_function("!document.querySelector('#solve').disabled")
                page.locator('#solve').click()
                page.locator('#compare-solvers').wait_for()
                assert 'Karar Özeti' in page.locator('#result').inner_text()
                assert 'Temel Senaryo' in page.locator('#result').inner_text()
                page.locator('#compare-solvers').click()
                page.locator('#comparison-output table').wait_for()
                assert 'Klasik Sezgisel' in page.locator('#comparison-output').inner_text()
                if family=='constrained_resource_allocation':
                    assert 'Toplam: 1 + 1 + 2 = 4' in page.locator('#result').inner_text()
                    assert 'R1' in page.locator('#result').inner_text()
                    page.locator('#scenario-capacity').fill('1')
                    with page.expect_download() as info:page.locator('#export-json').click()
                    assert info.value.suggested_filename.endswith('.json')
                else:
                    assert page.locator('.gantt-row').count()==2
                    assert 'Makine Kullanımı' in page.locator('#result').inner_text()
                page.locator('#run-scenario').click()
                page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
                assert 'Bu senaryoda geçerli çözüm bulunamadı.' in page.locator('#scenario-output').inner_text() or 'Δ' in page.locator('#scenario-output').inner_text()
                assert 'Temel Senaryo' in page.locator('#result').inner_text()
                page.locator('#restore-baseline').click()
                assert page.locator('#scenario-output').inner_text()==''
            assert not errors
            browser.close()
    finally:
        server.terminate();server.communicate(timeout=5)
