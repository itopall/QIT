"""Real HTTP and Chrome acceptance for production import and decision support."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from qit_solver.business.production_import import template_bytes

ROOT=Path(__file__).resolve().parents[1]


def test_production_import_browser(tmp_path):
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    machines=tmp_path/'machines.csv';jobs=tmp_path/'jobs.csv';excel=tmp_path/'production.xlsx'
    machines.write_bytes(template_bytes('machines'));jobs.write_bytes(template_bytes('jobs'));excel.write_bytes(template_bytes('excel'))
    jobs_again=tmp_path/'jobs-again.csv';jobs_again.write_bytes(template_bytes('jobs'))
    machines_again=tmp_path/'machines-again.csv';machines_again.write_bytes(template_bytes('machines'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env={k:v for k,v in os.environ.items() if k not in ('ANTHROPIC_API_KEY','QIT_RUN_ANTHROPIC_LIVE')}
    server=subprocess.Popen([sys.executable,'-m','qit_solver','web','--port',str(port)],cwd=ROOT,env=env,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try:
                httpx.get(f'http://127.0.0.1:{port}/',timeout=.5).raise_for_status();break
            except (httpx.ConnectError,httpx.ReadTimeout):
                time.sleep(.05)
        else: pytest.fail('local server did not start')
        with playwright.sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(chrome),headless=True,args=['--no-sandbox'])
            page=browser.new_page(accept_downloads=True)
            errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/')
            page.locator('[data-workflow=production]').click()
            page.locator('#production-entry-import').click()
            assert page.locator('#manual-editor').is_hidden()
            page.locator('#production-machines').set_input_files(str(machines))
            page.locator('#production-jobs').set_input_files(str(jobs_again))
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            assert 'Makine sayısı: 3 · İş sayısı: 3' in page.locator('#production-import-preview').inner_text()
            assert page.locator('#solve').is_disabled()
            page.locator('#production-jobs').set_input_files(str(jobs))
            assert page.locator('#production-approve').is_disabled()
            assert page.locator('#production-import-preview').inner_text()==''
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator('#production-machines').set_input_files(str(machines_again))
            assert page.locator('#production-approve').is_disabled()
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator('#production-approve').click()
            assert page.locator('#manual-editor').is_visible()
            assert page.locator('#matrix tbody tr').count()==3
            assert page.locator('#solve').is_disabled()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            csv_canonical=page.locator('#model-preview pre').first.inner_text()
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert 'Planın Toplam Süresi' in page.locator('#result').inner_text()
            assert page.locator('.gantt-block').count()==3
            page.locator('#compare-solvers').click()
            page.wait_for_function("document.querySelector('#comparison-output').textContent.includes('Çözücü Karşılaştırması')")
            with page.expect_download() as download_info:
                page.locator('#export-json').click()
            assert download_info.value.suggested_filename=='qit-validated-result.json'
            page.locator('#scenario-target').select_option('CNC-1')
            page.locator('#run-scenario').click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            assert 'Yeni plan uygulanabilir' in page.locator('#scenario-output').inner_text()
            page.locator('#restore-baseline').click()
            assert page.locator('#scenario-output').inner_text()==''
            assert page.locator('.gantt-block').count()==3
            page.locator('#production-entry-import').click()
            page.locator('#production-workbook').set_input_files(str(excel))
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator('#production-approve').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            assert page.locator('#model-preview pre').first.inner_text()==csv_canonical
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert not errors
            browser.close()
    finally:
        server.terminate();server.wait(timeout=5)


def test_manual_matrix_edits_preserved_when_job_and_machine_counts_change():
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("local Chrome unavailable")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    server = subprocess.Popen(
        [sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(80):
            try:
                httpx.get(f"http://127.0.0.1:{port}/", timeout=0.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(0.05)
        else:
            pytest.fail("local server did not start")
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{port}/")
            page.locator("[data-workflow=production]").click()
            page.locator("#production-entry-manual").click()
            assert page.locator("#manual-editor").is_visible()

            page.locator("#entities").fill("Parça-A,Parça-B")
            page.locator("#targets").fill("CNC-1,CNC-2")
            cell_a_1 = page.locator('[data-cost="parallel_machine_scheduling|Parça-A|CNC-1"]')
            cell_b_2 = page.locator('[data-cost="parallel_machine_scheduling|Parça-B|CNC-2"]')
            cell_a_1.fill("42")
            cell_b_2.fill("17")

            # İş sayısını artır
            page.locator("#entities").fill("Parça-A,Parça-B,Parça-C")
            assert page.locator("#matrix tbody tr").count() == 3
            assert cell_a_1.input_value() == "42"
            assert cell_b_2.input_value() == "17"

            # Makine sayısını artır
            page.locator("#targets").fill("CNC-1,CNC-2,Lazer-1")
            assert page.locator("#matrix thead th").count() == 4
            assert cell_a_1.input_value() == "42"
            assert cell_b_2.input_value() == "17"

            # İş ve makine sayısını azalt
            page.locator("#entities").fill("Parça-A,Parça-B")
            page.locator("#targets").fill("CNC-1,CNC-2")
            assert page.locator("#matrix tbody tr").count() == 2
            assert page.locator("#matrix thead th").count() == 3
            assert cell_a_1.input_value() == "42"
            assert cell_b_2.input_value() == "17"

            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)


def _matrix_cell_values(page):
    return page.evaluate(
        """() => {
            const out = {};
            for (const input of document.querySelectorAll('#matrix input[data-cost]')) {
                out[input.dataset.cost] = input.value;
            }
            return out;
        }"""
    )


def _start_web_server():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'QIT_RUN_ANTHROPIC_LIVE')}
    server = subprocess.Popen(
        [sys.executable, '-m', 'qit_solver', 'web', '--port', str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(80):
        try:
            httpx.get(f'http://127.0.0.1:{port}/', timeout=.5).raise_for_status()
            return server, port
        except (httpx.ConnectError, httpx.ReadTimeout):
            time.sleep(.05)
    server.terminate()
    server.wait(timeout=5)
    pytest.fail('local server did not start')


def test_production_excel_transfer_replaces_example_matrix(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    server, port = _start_web_server()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=['--no-sandbox'])
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/')
            page.locator('[data-workflow=production]').click()

            # 1. Load example data first (the UAT-04 precondition).
            page.locator('#example').click()
            assert _matrix_cell_values(page) == {
                'parallel_machine_scheduling|Parça-A|CNC-1': '10',
                'parallel_machine_scheduling|Parça-A|CNC-2': '14',
                'parallel_machine_scheduling|Parça-A|Lazer-1': '8',
                'parallel_machine_scheduling|Parça-B|CNC-1': '6',
                'parallel_machine_scheduling|Parça-B|CNC-2': '7',
                'parallel_machine_scheduling|Parça-B|Lazer-1': '12',
                'parallel_machine_scheduling|Parça-C|CNC-1': '15',
                'parallel_machine_scheduling|Parça-C|CNC-2': '9',
                'parallel_machine_scheduling|Parça-C|Lazer-1': '11',
            }

            # 2. Download Excel template from UI, preview, and transfer to form.
            page.locator('#production-entry-import').click()
            with page.expect_download() as dl_info:
                page.locator('a[href="/v1/business/production/template/excel"]').click()
            assert dl_info.value.suggested_filename == 'qit-production-excel.xlsx'
            excel_path = tmp_path / dl_info.value.suggested_filename
            dl_info.value.save_as(str(excel_path))

            page.locator('#production-workbook').set_input_files(str(excel_path))
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            preview_text = page.locator('#production-import-preview').inner_text()
            assert 'Makine sayısı: 3 · İş sayısı: 3' in preview_text
            assert 'Lazer-1: 9' in preview_text

            page.locator('#production-approve').click()
            assert page.locator('#manual-editor').is_visible()
            assert page.locator('#entities').input_value() == 'Parça-A,Parça-B,Parça-C'
            assert page.locator('#targets').input_value() == 'CNC-1,CNC-2,Lazer-1'

            # 3. Verify form cells match Excel data with no stale example durations.
            assert _matrix_cell_values(page) == {
                'parallel_machine_scheduling|Parça-A|CNC-1': '',
                'parallel_machine_scheduling|Parça-A|CNC-2': '',
                'parallel_machine_scheduling|Parça-A|Lazer-1': '9',
                'parallel_machine_scheduling|Parça-B|CNC-1': '6',
                'parallel_machine_scheduling|Parça-B|CNC-2': '6',
                'parallel_machine_scheduling|Parça-B|Lazer-1': '',
                'parallel_machine_scheduling|Parça-C|CNC-1': '4',
                'parallel_machine_scheduling|Parça-C|CNC-2': '4',
                'parallel_machine_scheduling|Parça-C|Lazer-1': '',
            }

            # 4. Validate and solve to ensure optimization uses Excel data, not old example data.
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            import json
            canonical = json.loads(page.locator('#model-preview pre').first.text_content())
            assert canonical['processing_times'] == {
                'Parça-A': {'Lazer-1': 9},
                'Parça-B': {'CNC-1': 6, 'CNC-2': 6},
                'Parça-C': {'CNC-1': 4, 'CNC-2': 4},
            }
            assert canonical['job_eligibility'] == {
                'Parça-A': ['Lazer-1'],
                'Parça-B': ['CNC-1', 'CNC-2'],
                'Parça-C': ['CNC-1', 'CNC-2'],
            }
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert '9' in page.locator('#result').inner_text()
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)


def test_production_csv_transfer_replaces_example_and_previous_import(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = Path('/usr/bin/google-chrome')
    if not chrome.exists():
        pytest.skip('local Chrome unavailable')
    server, port = _start_web_server()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=['--no-sandbox'])
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/')
            page.locator('[data-workflow=production]').click()
            page.locator('#example').click()

            page.locator('#production-entry-import').click()
            with page.expect_download() as dl_m:
                page.locator('a[href="/v1/business/production/template/machines"]').click()
            machines_csv = tmp_path / dl_m.value.suggested_filename
            dl_m.value.save_as(str(machines_csv))

            with page.expect_download() as dl_j:
                page.locator('a[href="/v1/business/production/template/jobs"]').click()
            jobs_csv = tmp_path / dl_j.value.suggested_filename
            dl_j.value.save_as(str(jobs_csv))

            page.locator('#production-machines').set_input_files(str(machines_csv))
            page.locator('#production-jobs').set_input_files(str(jobs_csv))
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator('#production-approve').click()

            assert _matrix_cell_values(page) == {
                'parallel_machine_scheduling|Parça-A|CNC-1': '',
                'parallel_machine_scheduling|Parça-A|CNC-2': '',
                'parallel_machine_scheduling|Parça-A|Lazer-1': '9',
                'parallel_machine_scheduling|Parça-B|CNC-1': '6',
                'parallel_machine_scheduling|Parça-B|CNC-2': '6',
                'parallel_machine_scheduling|Parça-B|Lazer-1': '',
                'parallel_machine_scheduling|Parça-C|CNC-1': '4',
                'parallel_machine_scheduling|Parça-C|CNC-2': '4',
                'parallel_machine_scheduling|Parça-C|Lazer-1': '',
            }

            # Second CSV transfer with updated durations and eligibility must overwrite first import.
            jobs_csv_2 = tmp_path / 'jobs_v2.csv'
            jobs_csv_2.write_text(
                '\ufeffname,processing_times,eligible_machines\n'
                'Parça-A,"{""CNC-1"":12}",CNC-1\n'
                'Parça-B,"{""Lazer-1"":5}",Lazer-1\n'
                'Parça-C,"{""CNC-2"":7}",CNC-2\n',
                encoding='utf-8',
            )
            page.locator('#production-entry-import').click()
            page.locator('#production-machines').set_input_files(str(machines_csv))
            page.locator('#production-jobs').set_input_files(str(jobs_csv_2))
            page.locator('#production-preview-button').click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator('#production-approve').click()

            assert _matrix_cell_values(page) == {
                'parallel_machine_scheduling|Parça-A|CNC-1': '12',
                'parallel_machine_scheduling|Parça-A|CNC-2': '',
                'parallel_machine_scheduling|Parça-A|Lazer-1': '',
                'parallel_machine_scheduling|Parça-B|CNC-1': '',
                'parallel_machine_scheduling|Parça-B|CNC-2': '',
                'parallel_machine_scheduling|Parça-B|Lazer-1': '5',
                'parallel_machine_scheduling|Parça-C|CNC-1': '',
                'parallel_machine_scheduling|Parça-C|CNC-2': '7',
                'parallel_machine_scheduling|Parça-C|Lazer-1': '',
            }
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('.gantt-row') !== null")
            assert '12' in page.locator('#result').inner_text()
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
