"""Task 16 browser acceptance over real local HTTP, without an LLM API key."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_business_workforce_browser():
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != 'ANTHROPIC_API_KEY'}
    server = subprocess.Popen([sys.executable, '-m', 'qit_solver', 'web', '--port', str(port)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/', timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail('local browser server did not start')
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=['--no-sandbox'])
            page = browser.new_page()
            errors = []
            model_requests = []
            scenario_requests = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: model_requests.append(request.post_data_json) if request.url.endswith('/v1/business/workforce/model') else None)
            page.on('request', lambda request: scenario_requests.append(request.post_data_json) if request.url.endswith('/v1/decision/scenario') else None)
            page.goto(f'http://127.0.0.1:{port}/')
            page.locator('[data-workflow=workforce]').click()
            assert page.locator('#business-editor').is_visible()
            assert page.locator('#manual-editor').is_hidden()
            assert page.locator('#business-mode').inner_text() == 'Gerçek İşletme Verileri'
            page.locator('#example').click()
            assert page.locator('#business-employees tbody tr').count() == 3
            assert page.locator('#business-tasks tbody tr').count() == 4
            assert 'Montaj, Paketleme' in page.locator('#business-employees').inner_text() or page.locator('#business-employees input[data-field=skills]').first.input_value() == 'Montaj, Paketleme'
            assert page.locator('#business-tasks input[data-field=duration_hours]').first.input_value() == '2'
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            assert model_requests[-1]['problem']['employees'][0]['hourly_cost'] == 300
            preview = page.locator('#model-preview').inner_text()
            assert 'QIT İşletme Verilerinizden Bu Modeli Oluşturdu' in preview
            assert '300 TL/saat × 2 saat = 600 TL' in preview
            assert 'Uygun değil' in preview and 'Gerekli “Montaj” yetkinliği yok' in preview
            assert 'Tüm işlerin atanması zorunlu' in preview and 'DROP: Kapalı' not in preview
            assert page.locator('#model-preview details').evaluate('(node) => !node.open')
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            result = page.locator('#result').inner_text()
            assert 'Montaj' in result and 'Ahmet' in result
            assert '600 TL' in result and 'Toplam tahmini işçilik maliyeti: 1.625 TL' in result
            assert 'Ahmet gerekli Montaj yetkinliğine sahip' in result
            assert 'Bu sonuç yalnızca girilen' in result
            assert page.locator('#scenario-target').input_value() == ''
            assert page.locator('#run-scenario').is_disabled()
            page.locator('#scenario-target').select_option('Mehmet')
            page.locator('#scenario-capacity').fill('1')
            assert 'Mehmet kapasitesi: 2 → 1' in page.locator('.scenario-intent').inner_text()
            assert 'Mehmet için senaryoyu çöz' in page.locator('#run-scenario').inner_text()
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert scenario_requests[-1]['operation'] == {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1}
            impact = page.locator('#scenario-output').inner_text()
            assert '1.625 TL → 1.675 TL' in impact and 'Δ +50 TL' in impact
            assert 'Paketleme' in impact and 'Ahmet' in impact
            assert '1/1' in impact
            assert '1.625 TL' in page.locator('#result').inner_text()
            page.locator('#restore-baseline').click()
            assert page.locator('#scenario-output').inner_text() == ''
            assert 'Toplam tahmini işçilik maliyeti: 1.625 TL' in page.locator('#result').inner_text()
            page.locator('#result details').filter(has_text='Gelişmiş karar araçları').first.locator('summary').click()
            page.locator('#compare-solvers').click()
            page.locator('#comparison-output table').wait_for()
            assert 'Kesin çözüm optimumu kanıtlayabilir' in page.locator('#comparison-output').inner_text()
            page.locator('#business-tasks tbody tr').first.locator('[data-field=required_skill]').fill('Kaynak')
            page.locator('#validate').click()
            page.wait_for_function("document.querySelector('#work-status').textContent.includes('yetkinliğine sahip çalışan bulunamadı')")
            assert 'Kaynak işi' not in page.locator('#work-status').inner_text()  # Montaj is the task.
            assert 'Uygun yetkinliğe sahip çalışan ekleyin' in page.locator('#model-preview').inner_text()
            assert 'Impossible problem' not in page.locator('#model-preview').inner_text()
            page.locator('#manual-mode').click()
            assert page.locator('#manual-editor').is_visible()
            page.locator('#example').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            page.locator('#scenario-target').select_option('Ahmet')
            page.locator('#scenario-capacity').fill('1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert 'Yeni plan uygulanabilir' in page.locator('#scenario-output').inner_text()
            page.locator('[data-workflow=production]').click()
            page.locator('#example').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert 'Parça-A' in page.locator('#result').inner_text()
            page.locator('#scenario-target').select_option('CNC-1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert 'CNC-1 bugün kullanılamıyor' in page.locator('#scenario-output').inner_text()
            assert 'Yeni plan uygulanabilir' in page.locator('#scenario-output').inner_text()
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
