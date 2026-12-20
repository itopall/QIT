"""MVP-06: JSON problem panel over /v1/solve and loopback-only `qit web`."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.cli import _is_loopback

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples" / "resource_allocation_sample.json").read_text())
SCHED = json.loads((ROOT / "examples" / "parallel_machine_scheduling_sample.json").read_text())


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url='http://127.0.0.1', raise_server_exceptions=False) as c:
        yield c


def test_panel_is_served_and_renders_text_only(client):
    page = client.get('/').text
    for node in ('id="json-problem"', 'id="json-solver"', 'id="json-solve"', 'id="json-compare"', '/static/json_solve.js'):
        assert node in page
    js = client.get('/static/json_solve.js')
    assert js.status_code == 200
    assert 'innerHTML' not in js.text and "'/v1/solve'" in js.text and 'include_evidence: true' in js.text
    # #495/#496: kanıtsız 422 kodları Türkçe etiketle ve kanıtlanmadığı açıkça yazılarak gösterilir.
    assert "HEURISTIC_NO_ALLOCATION:'Sezgisel yöntem kaynak tahsisi bulamadı; çözümsüzlük kanıtlanmadı'" in js.text
    assert "NO_VALID_CANDIDATE:'Karşılaştırmada geçerli aday bulunamadı; çözümsüzlük kanıtlanmadı'" in js.text


def test_embedded_examples_match_repository_examples(client):
    # The panel embeds the repository samples; the classical optimum it shows must be the proven one.
    exact = client.post('/v1/solve', json={'problem': RA, 'solver': 'exact_reference', 'include_evidence': True}).json()
    assert exact['evidence']['evidence_class'] == 'VALIDATED_PROVEN_OPTIMAL' and exact['evidence']['objective'] == 14.0
    sched = client.post('/v1/solve', json={'problem': SCHED, 'solver': 'auto', 'include_evidence': True}).json()
    assert sched['evidence']['proof_status'] == 'PROVEN_OPTIMAL' and sched['objective_value'] == 5.0


def test_quantum_result_is_labelled_simulator_and_errors_are_explicit(client):
    quantum = client.post('/v1/solve', json={'problem': RA, 'solver': 'quantum_local', 'include_evidence': True}).json()
    ev = quantum['evidence']
    assert ev['evidence_class'] == 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR' and ev['proof_status'] == 'NONE'
    assert ev['feasible'] is True and ev['objective'] >= 14.0
    unsupported = client.post('/v1/solve', json={'problem': SCHED, 'solver': 'quantum_local', 'include_evidence': True})
    assert unsupported.status_code == 422 and unsupported.json()['error']['code'] == 'UNSUPPORTED_CAPABILITY'
    bogus = client.post('/v1/solve', json={'problem': RA, 'solver': 'bogus'})
    assert bogus.status_code == 422 and bogus.json()['error']['code'] == 'UNSUPPORTED_SOLVER'
    invalid = client.post('/v1/solve', json={'problem': {**RA, 'capacities': {'Worker1': -1, 'Worker2': 1}}})
    assert invalid.status_code == 400 and invalid.json()['error']['code'] == 'INVALID_PROBLEM'


@pytest.mark.parametrize('host,expected', [('127.0.0.1', True), ('127.0.0.2', True), ('::1', True), ('localhost', True),
                                           ('0.0.0.0', False), ('::', False), ('192.168.1.5', False), ('example.com', False)])
def test_loopback_classification(host, expected):
    assert _is_loopback(host) is expected


def test_web_rejects_non_loopback_host_by_default():
    run = subprocess.run([sys.executable, '-m', 'qit_solver', 'web', '--host', '0.0.0.0', '--port', '1'],
                         cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert run.returncode == 2 and 'loopback' in run.stderr and 'QIT running' not in run.stdout


def test_browser_json_solve_compare_and_errors():
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != 'ANTHROPIC_API_KEY'}
    process = subprocess.Popen([sys.executable, '-m', 'qit_solver', 'web', '--port', str(port)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/', timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail('local server did not start')
        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(chrome), headless=True, args=['--no-sandbox'])
            page = browser.new_page()
            errors, solves = [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: solves.append(request.post_data_json) if request.url.endswith('/v1/solve') else None)
            page.goto(f'http://127.0.0.1:{port}/')
            done = "!document.querySelector('#json-solve').disabled"

            page.locator('#json-example').select_option('ra')
            page.locator('#json-load').click()
            page.locator('#json-solver').select_option('exact_reference')
            page.locator('#json-solve').click()
            page.wait_for_function(done)
            text = page.locator('#json-result').inner_text()
            assert 'VALIDATED_PROVEN_OPTIMAL' in text and 'Kanıtlanmış optimum' in text and '14' in text
            assert 'Uygulanabilir' in text and 'Çözücü Süresi' in text
            assert solves[-1]['solver'] == 'exact_reference' and solves[-1]['include_evidence'] is True
            assert {k: v for k, v in solves[-1]['problem'].items()} == {k: v for k, v in RA.items() if k != 'metadata'}

            page.locator('#json-solver').select_option('quantum_local')
            page.locator('#json-solve').click()
            page.wait_for_function(done)
            text = page.locator('#json-result').inner_text()
            assert 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR' in text and 'Optimum kanıtlanmadı' in text
            assert 'QPU' in text and 'Kuantum simülasyonu' in text and 'Seed' in text

            page.locator('#json-compare').click()
            page.wait_for_function(done)
            assert [s['solver'] for s in solves[-4:]] == ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local']
            rows = page.locator('#json-result table tbody tr')
            assert rows.count() == 4
            for row_text in rows.all_inner_texts():
                assert 'VALID' in row_text
            table = page.locator('#json-result table').inner_text()
            assert 'CP-SAT' in table and 'Kesin Çözüm' in table and 'Klasik Sezgisel' in table and 'Deneysel Kuantum' in table
            assert '+0' in table and 'kanıtlanmış optimumu 14 ' in page.locator('#json-result').inner_text()
            assert 'Karşılaştırma tamamlandı: 4/4 çözücü doğrulanmış sonuç verdi.' in page.locator('#json-status').inner_text()

            page.locator('#json-example').select_option('sched')
            page.locator('#json-load').click()
            page.locator('#json-solver').select_option('quantum_local')
            page.locator('#json-solve').click()
            page.wait_for_function(done)
            assert 'UNSUPPORTED_CAPABILITY' in page.locator('#json-status').inner_text()
            assert page.locator('#json-status.error').count() == 1 and page.locator('#json-result dl').count() == 0

            page.locator('#json-problem').fill('{"problem_type": ')
            page.locator('#json-solve').click()
            assert 'Geçersiz JSON' in page.locator('#json-status').inner_text()
            assert errors == []
            browser.close()
    finally:
        process.terminate()
        process.wait(timeout=10)
