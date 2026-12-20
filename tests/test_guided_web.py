"""Local HTTP/browser acceptance for the guided Task 15 presentation layer."""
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

ROOT = Path(__file__).resolve().parents[1]


def test_real_names_remain_canonical_and_units_are_presentation_only():
    ra = {"problem_id": "web-local", "problem_kind": "constrained_resource_allocation", "objective": "total_cost", "tasks": ["Paketleme", "Kalite Kontrol", "Montaj", "Sevkiyat"], "resources": ["Ahmet", "Mehmet", "Ayşe"], "capacities": {"Ahmet": 3, "Mehmet": 2, "Ayşe": 4}, "cost_matrix": {"Paketleme": {"Ahmet": 2, "Mehmet": 4, "Ayşe": 1}, "Kalite Kontrol": {"Ahmet": 5, "Mehmet": 2, "Ayşe": 1}, "Montaj": {"Ahmet": 1, "Mehmet": 4, "Ayşe": 3}, "Sevkiyat": {"Ahmet": 4, "Mehmet": 1, "Ayşe": 2}}, "drop_enabled": False}
    sched = {"problem_id": "web-local", "problem_kind": "parallel_machine_scheduling", "objective": "makespan", "jobs": ["Parça-A", "Parça-B", "Parça-C"], "machines": ["CNC-1", "CNC-2", "Lazer-1"], "processing_times": {"Parça-A": {"CNC-1": 10, "CNC-2": 14, "Lazer-1": 8}, "Parça-B": {"CNC-1": 6, "CNC-2": 7, "Lazer-1": 12}, "Parça-C": {"CNC-1": 15, "CNC-2": 9, "Lazer-1": 11}}}
    with TestClient(app, base_url='http://127.0.0.1') as client:
        for raw, names in [(ra, ["Ahmet", "Ayşe", "Paketleme"]), (sched, ["CNC-1", "Lazer-1", "Parça-A"])]:
            model = client.post('/v1/model', json={'problem': raw}).json()
            assert model['status'] == 'READY'
            canonical = model['canonical_problem']
            assert all(name in str(canonical) for name in names)
            assert 'unit' not in str(canonical).lower()
            decision = client.post('/v1/decision/solve', json={'problem': canonical, 'solver': 'auto'}).json()
            assert decision['analysis']['validation_status'] == 'VALID'
            assert decision['analysis']['optimality_status'] in ('PROVEN_MODEL_OPTIMUM', 'NOT_PROVEN')


def test_guided_browser_workforce_and_production():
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
            errors = []
            model_requests = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: model_requests.append(request.post_data_json) if request.url.endswith('/v1/model') else None)
            page.goto(f'http://127.0.0.1:{port}/')
            assert 'Ne optimize etmek istiyorsunuz?' in page.locator('h1').inner_text()
            page.locator('[data-workflow=workforce]').click()
            assert page.locator('#business-editor').is_visible()
            page.locator('#manual-mode').click()
            page.locator('#example').click()
            assert page.locator('#entities').input_value() == 'Paketleme,Kalite Kontrol,Montaj,Sevkiyat'
            assert page.locator('#targets').input_value() == 'Ahmet,Mehmet,Ayşe'
            assert page.locator('#cost-unit').input_value() == 'Atama değeri'
            page.locator('#cost-unit').select_option('Ceza puanı')
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            assert model_requests[-1]['problem']['tasks'][0] == 'Paketleme'
            assert 'Ceza puanı' not in str(model_requests[-1])
            assert 'QIT Probleminizi Böyle Modelledi' in page.locator('#model-preview').inner_text()
            assert 'Ahmet en fazla 3 iş' in page.locator('#model-preview').inner_text()
            details = page.locator('#model-preview details')
            assert not details.evaluate('(x) => x.open')
            details.locator('summary').click()
            assert 'constrained_resource_allocation' in details.inner_text()
            assert page.locator('#solver').input_value() == 'auto'
            page.locator('#solver-details summary').click()
            assert page.locator('#solver option[value=quantum_local]').count() == 1
            page.locator('#solver').select_option('classical_heuristic')
            page.locator('#solver').select_option('auto')
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            result = page.locator('#result').inner_text()
            assert 'Paketleme' in result and 'Ayşe' in result and 'Ceza puanı' in result
            assert 'CP-SAT:' in result and 'Karar Özeti' in result
            assert 'Kesin Çözüm:' in page.evaluate("solverExplanation({solver:'exact_reference', optimality_status:'PROVEN_MODEL_OPTIMUM'})")
            assert 'global optimum olduğu kanıtlanmamıştır' in page.evaluate("solverExplanation({solver:'classical_heuristic'})")
            quantum_words = page.evaluate("solverExplanation({solver:'quantum_local'})")
            assert 'Deneysel Kuantum' in quantum_words and 'bağımsız olarak doğrulanmıştır' in quantum_words
            assert 'Kuantum üstünlüğü iddia edilmez' in quantum_words
            assert 'Çalışan Kapasitesi' in result and 'Optimallik' in result
            page.locator('#scenario-target').select_option('Ahmet')
            page.locator('#scenario-capacity').fill('1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            impact = page.locator('#scenario-output').inner_text()
            assert 'Ahmet kapasitesi 3 → 1' in impact and 'Yeni plan uygulanabilir' in impact
            assert 'Δ' in impact
            page.locator('#capacities input[data-capacity=Ahmet]').fill('0')
            page.locator('#capacities input[data-capacity=Mehmet]').fill('0')
            page.locator('#capacities input[data-capacity="Ayşe"]').fill('0')
            page.locator('#validate').click()
            page.wait_for_function("document.querySelector('#work-status').textContent.includes('Toplam çalışan kapasitesi')")
            assert 'Olası seçenekler' in page.locator('#model-preview').inner_text()
            assert 'Impossible problem' not in page.locator('#model-preview').inner_text()
            page.locator('[data-workflow=production]').click()
            page.locator('#example').click()
            page.locator('#time-unit').select_option('saat')
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            assert model_requests[-1]['problem']['jobs'][0] == 'Parça-A'
            assert 'saat' not in str(model_requests[-1])
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            result = page.locator('#result').inner_text()
            assert 'Parça-A' in result and 'Lazer-1' in result and 'Görsel Çizelge' in result and 'saat' in result
            page.locator('#scenario-target').select_option('CNC-1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert 'CNC-1 bugün kullanılamıyor' in page.locator('#scenario-output').inner_text()
            assert 'Yeni plan uygulanabilir' in page.locator('#scenario-output').inner_text()
            page.locator('[data-workflow=advanced]').click()
            assert 'Gelişmiş / Matematiksel Model' in page.locator('#workflow-title').inner_text()
            assert page.locator('#family option').count() == 2
            assert page.locator('#description-title').inner_text() == 'Probleminizi Anlatın'
            assert not errors
            browser.close()
    finally:
        process.terminate()
        process.wait(timeout=5)
