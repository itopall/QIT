"""Browser behavior for Task 27B baseline and What-If JSON downloads."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_i10_download_switches_to_verified_scenario_and_resets():
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    raw = {'problem_id': 'calendar-export', 'problem_type': 'parallel_machine_scheduling',
           'jobs': ['J'], 'machines': ['M1', 'M2'],
           'processing_times': {'J': {'M1': 2, 'M2': 3}},
           'machine_calendars': {'M1': {'available': [[0, 5]], 'maintenance': [[3, 4]]},
                                 'M2': {'available': [[0, 5]]}},
           'horizon': 5, 'time_unit': 'minute'}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'QIT_RUN_ANTHROPIC_LIVE')}
    server = subprocess.Popen([sys.executable, '-m', 'qit_solver', 'web', '--port', str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/', timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail('local server did not start')
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=['--no-sandbox'])
            page = browser.new_page(accept_downloads=True)
            page.goto(f'http://127.0.0.1:{port}/')
            page.evaluate("""async raw => {
                const response = await fetch('/v1/decision/solve', {method:'POST',
                    headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({problem:raw, solver:'exact_reference'})});
                if (!response.ok) throw new Error('baseline solve failed');
                baselineDecision=await response.json(); renderDecision();
            }""", raw)

            def downloaded():
                with page.expect_download() as info:
                    page.locator('#export-json').click()
                return json.loads(Path(info.value.path()).read_text())

            assert downloaded()['problem'] == raw
            page.locator('#scenario-target').select_option('M1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Yeni plan uygulanabilir')")
            packet = downloaded()
            assert packet['impact']['outcome'] == 'FEASIBLE'
            assert packet['impact']['feasible'] is True
            assert packet['scenario_problem']['machine_calendars'] == {'M2': raw['machine_calendars']['M2']}
            assert packet['scenario']['problem'] == packet['scenario_problem']
            assert packet['scenario']['analysis']['validation_status'] == 'VALID'
            assert packet['scenario']['analysis']['optimality_status'] == 'PROVEN_MODEL_OPTIMUM'

            page.route('**/v1/decision/scenario', lambda route: route.fulfill(status=422,
                content_type='application/json', body='{"error":{"code":"TEST_FAILURE","message":"failed"}}'))
            page.locator('#run-scenario').click()
            page.wait_for_function("!document.querySelector('#scenario-output').textContent.includes('Senaryo çözülüyor')")
            assert page.locator('#scenario-output').inner_text()
            assert downloaded()['problem'] == raw
            assert 'impact' not in downloaded()
            page.unroute('**/v1/decision/scenario')

            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Yeni plan uygulanabilir')")
            assert downloaded()['impact']['outcome'] == 'FEASIBLE'
            page.evaluate("document.querySelector('#scenario-target').value=''")
            page.locator('#run-scenario').click()
            assert 'impact' not in downloaded()
            page.locator('#scenario-target').select_option('M1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Yeni plan uygulanabilir')")
            assert downloaded()['impact']['outcome'] == 'FEASIBLE'
            page.evaluate("""async raw => {
                canonical=raw; document.querySelector('#solver').value='exact_reference'; await solve();
            }""", raw)
            assert downloaded()['problem'] == raw
            assert 'impact' not in downloaded()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
