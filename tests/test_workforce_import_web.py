"""Real local HTTP/browser acceptance for Task 17 approval and decision flow."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures' / 'workforce_import'


def test_import_preview_approval_solver_what_if_and_existing_workflows():
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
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
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/')
            page.locator('[data-workflow=workforce]').click()
            page.locator('#entry-import').click()
            assert page.locator('#business-entry-manual').is_hidden()
            page.locator('#import-employees').set_input_files(str(FIXTURES / 'employees.csv'))
            page.locator('#import-tasks').set_input_files(str(FIXTURES / 'tasks.csv'))
            assert page.locator('#import-approve').is_disabled()
            page.locator('#import-preview-button').click()
            page.wait_for_function("!document.querySelector('#import-approve').disabled")
            assert 'Çalışan sayısı: 3 · İş sayısı: 4' in page.locator('#import-preview').inner_text()
            assert page.locator('#solve').is_disabled()
            assert page.locator('#result').inner_text() == 'Çözüm burada görünecek.'
            page.locator('#import-tasks').set_input_files(str(FIXTURES / 'employees.csv'))
            assert page.locator('#import-approve').is_disabled()
            assert page.locator('#import-preview').inner_text() == ''
            page.locator('#import-tasks').set_input_files(str(FIXTURES / 'tasks_missing_skill.csv'))
            page.locator('#import-preview-button').click()
            page.wait_for_function("document.querySelector('#import-status').textContent.includes('hata var')")
            assert 'Kaynak' in page.locator('#import-preview').inner_text()
            assert page.locator('#import-approve').is_disabled()
            page.locator('#import-tasks').set_input_files(str(FIXTURES / 'tasks.csv'))
            page.locator('#import-preview-button').click()
            page.wait_for_function("!document.querySelector('#import-approve').disabled")
            page.locator('#import-approve').click()
            assert page.locator('#business-entry-manual').is_visible()
            assert page.locator('#business-employees tbody tr').count() == 3
            assert page.locator('#business-tasks tbody tr').count() == 4
            assert page.locator('#solve').is_disabled()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            assert 'Toplam tahmini işçilik maliyeti: 1.625 TL' in page.locator('#result').inner_text()
            page.locator('#scenario-target').select_option('Mehmet')
            page.locator('#scenario-capacity').fill('1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert '1.625 TL → 1.675 TL' in page.locator('#scenario-output').inner_text()
            page.locator('#entry-import').click()
            page.locator('#import-workbook').set_input_files(str(FIXTURES / 'workforce.xlsx'))
            page.locator('#import-preview-button').click()
            page.wait_for_function("!document.querySelector('#import-approve').disabled")
            assert 'Çalışan sayısı: 3 · İş sayısı: 4' in page.locator('#import-preview').inner_text()
            assert page.locator('#solve').is_disabled()
            page.locator('#import-approve').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#run-scenario') !== null")
            assert '1.625 TL' in page.locator('#result').inner_text()
            page.locator('#manual-mode').click()
            page.locator('#example').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('[data-workflow=production]').click()
            page.locator('#example').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
