"""Local web shell and the API paths exercised by its browser client."""
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.cp_sat import is_ortools_available

RA = {"problem_id":"web-local","problem_kind":"constrained_resource_allocation","objective":"total_cost","tasks":["T1","T2","T3"],"resources":["R1","R2"],"capacities":{"R1":2,"R2":1},"cost_matrix":{"T1":{"R1":1,"R2":5},"T2":{"R1":4,"R2":1},"T3":{"R1":2,"R2":3}},"drop_enabled":False}
SCHED = {"problem_id":"web-local","problem_kind":"parallel_machine_scheduling","objective":"makespan","jobs":["J1","J2","J3"],"machines":["M1","M2"],"processing_times":{"J1":{"M1":2,"M2":4},"J2":{"M1":3,"M2":2},"J3":{"M1":1,"M2":5}}}

@pytest.fixture
def client():
    return TestClient(app, base_url='http://127.0.0.1', raise_server_exceptions=False)


def test_page_sections_assets_and_safe_rendering(client):
    page = client.get('/')
    assert page.status_code == 200 and '<html lang="tr">' in page.text
    for label in ('Problem Türü','Kaynak Atama','Makine Çizelgeleme','Problemi Doğrula','Çöz','Kullanılan Çözücü','Örnek Yükle','Probleminizi Anlatın'):
        # The solver label is constructed in the JS client.
        assert label in page.text or label in client.get('/static/app.js').text
    js = client.get('/static/app.js')
    assert js.status_code == 200
    assert 'textContent' in js.text and 'innerHTML' not in js.text
    assert 'ANTHROPIC_API_KEY' not in page.text + js.text
    assert client.get('/static/style.css').status_code == 200
    assert client.get('/static/../../README.md').status_code in (400, 404)


@pytest.mark.parametrize('problem,family,objective', [(RA,'constrained_resource_allocation','total_cost'),(SCHED,'parallel_machine_scheduling','makespan')])
def test_example_model_and_solve(client,problem,family,objective):
    model = client.post('/v1/model',json={'problem':problem}).json()
    assert model['status']=='READY' and model['classification']==family
    assert model['objective']==objective and model['canonical_problem']
    result = client.post('/v1/solve',json={'problem':model['canonical_problem'],'solver':'auto'}).json()
    assert result['validation_status']=='VALID' and result['objective_name']==objective
    if family == 'constrained_resource_allocation':
        if is_ortools_available():
            assert result['selected_solver'] == 'cp_sat'
        else:
            assert result['selected_solver'] in ('exact_reference', 'classical_heuristic')
        assert set(result['assignment']) == set(problem['tasks'])
        assert result['resource_usage']
    else:
        assert result['selected_solver'] in ('exact_reference', 'classical_heuristic')
        assert {x['job_id'] for x in result['solution']} == set(problem['jobs'])
        assert all(x['completion_time'] >= x['start_time'] for x in result['solution'])
    assert result['objective_value'] is not None


def test_missing_invalid_impossible_and_exact_guard(client):
    missing={**RA};missing.pop('capacities')
    assert client.post('/v1/model',json={'problem':missing}).json()['status']=='NEEDS_CLARIFICATION'
    for change in ({'capacities':{'R1':-1,'R2':1}}, {'tasks':['T1','T1']}, {'capacities':{'R1':0,'R2':0}}):
        bad={**RA,**change}
        assert client.post('/v1/model',json={'problem':bad}).json()['status']=='INVALID'
    bad={**SCHED,'processing_times':{'J1':{'M1':-1,'M2':4},'J2':{'M1':3,'M2':2},'J3':{'M1':1,'M2':5}}}
    assert client.post('/v1/model',json={'problem':bad}).json()['status']=='INVALID'
    large={**RA,'tasks':[f'T{i}' for i in range(18)],'cost_matrix':{f'T{i}':{'R1':1,'R2':2} for i in range(18)},'capacities':{'R1':18,'R2':18}}
    canonical=client.post('/v1/model',json={'problem':large}).json()['canonical_problem']
    response=client.post('/v1/solve',json={'problem':canonical,'solver':'exact_reference'})
    assert response.status_code==422 and response.json()['error']['code']=='EXACT_SAFETY_BOUND'
    assert client.post('/v1/solve',json={'problem':client.post('/v1/model',json={'problem':SCHED}).json()['canonical_problem'],'solver':'quantum_local'}).json()['error']['code']=='UNSUPPORTED_CAPABILITY'


def test_draft_requires_approval_and_no_solver_before_it(client):
    text='İşleri çalışanlara toplam atama maliyeti en düşük olacak şekilde dağıtmak istiyorum.'
    with patch('qit_solver.api.solve',side_effect=AssertionError('solver called')) as solver:
        response=client.post('/v1/interpret',json={'text':text,'data':RA,'interpreter':'deterministic'})
        assert response.status_code==200
        draft=response.json()['draft']
        assert draft['status']=='DRAFT_READY' and draft['approval_status']=='PENDING'
        assert response.json()['preview']
        assert client.post('/v1/solve-draft',json={'draft':draft}).json()['error']['code']=='APPROVAL_REQUIRED'
        solver.assert_not_called()
    result=client.post('/v1/solve-draft',json={'draft':draft,'approval':True,'solver':'auto'})
    assert result.status_code==200 and result.json()['validation_status']=='VALID'
    incomplete=client.post('/v1/interpret',json={'text':text}).json()['draft']
    assert incomplete['status']=='NEEDS_CLARIFICATION'
    assert client.post('/v1/solve-draft',json={'draft':incomplete,'approval':True}).status_code==422


def test_zero_key_api_compatibility_and_web_cli():
    env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'}
    with TestClient(app, base_url='http://127.0.0.1') as client:
        assert client.get('/health').status_code==200
        caps=client.get('/v1/capabilities').json()
        assert caps['configured_llm_providers']==[]
        for path in ('/v1/model','/v1/solve','/v1/solve-intake','/v1/interpret','/v1/solve-draft'):
            assert client.post(path,json={}).status_code != 404
    help_text=subprocess.check_output([sys.executable,'-m','qit_solver','web','--help'],env=env,text=True)
    assert '--host' in help_text and '--port' in help_text
    import socket
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    process=subprocess.Popen([sys.executable,'-m','qit_solver','web','--port',str(port)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd=Path(__file__).resolve().parents[1])
    try:
        assert process.stdout.readline().strip()==f'QIT running at http://127.0.0.1:{port}'
        for _ in range(60):
            try:
                with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=1) as http:
                    assert http.get('/').status_code==200
                    model=http.post('/v1/model',json={'problem':RA}).json()
                    assert model['status']=='READY'
                    result=http.post('/v1/solve',json={'problem':model['canonical_problem']}).json()
                    assert result['validation_status']=='VALID'
                    break
            except httpx.ConnectError:
                time.sleep(.05)
        else:
            pytest.fail('local server did not start')
    finally:
        process.terminate();process.communicate(timeout=5)


def test_browser_examples_approval_mobile_and_escaping():
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    import socket
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'}
    process=subprocess.Popen([sys.executable,'-m','qit_solver','web','--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=Path(__file__).resolve().parents[1])
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/',timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError,httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail('browser server did not start')
        with playwright.sync_playwright() as p:
            browser=p.chromium.launch(executable_path=str(chrome),headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':390,'height':844})
            errors=[]; solve_requests=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('request',lambda request:solve_requests.append(request.url) if '/v1/solve' in request.url else None)
            page.goto(f'http://127.0.0.1:{port}/')
            for family,label in [('constrained_resource_allocation','Toplam Maliyet'),('parallel_machine_scheduling','Tamamlanma Süresi')]:
                page.locator('#family').select_option(family)
                page.locator('#example').click()
                assert page.locator('#entities').input_value()
                page.locator('#validate').click()
                page.wait_for_function("!document.querySelector('#solve').disabled")
                page.locator('#solve').click()
                page.wait_for_function("document.querySelector('#result table') !== null")
                assert 'VALID' in page.locator('#result').inner_text()
                assert label in page.locator('#result').inner_text()
                assert 'Kullanılan Çözücü' in page.locator('#result').inner_text()
            assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
            page.locator('#family').select_option('constrained_resource_allocation')
            page.locator('#example').click()
            page.locator('#include-data').check()
            page.locator('#description').fill('İşleri çalışanlara toplam atama maliyeti en düşük olacak şekilde dağıtmak istiyorum.')
            before=len(solve_requests)
            page.locator('#interpret').click()
            page.wait_for_function("!document.querySelector('#approve').disabled")
            assert len(solve_requests)==before and page.locator('#solve-draft').is_disabled()
            page.locator('#approve').check()
            page.locator('#solve-draft').click()
            page.wait_for_function("document.querySelector('#draft-status').textContent.includes('Taslak çözüldü')")
            assert len(solve_requests)==before+1
            page.locator('#entities').fill('<img src=x onerror=alert(1)>,T2,T3')
            page.locator('#validate').click()
            page.wait_for_function("document.querySelector('#model-preview').textContent.includes('<img')")
            assert page.locator('#model-preview img').count()==0
            assert not errors
            browser.close()
    finally:
        process.terminate();process.communicate(timeout=5)
