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
    env={k:v for k,v in os.environ.items() if k not in ('OPENAI_API_KEY','QIT_RUN_OPENAI_LIVE')}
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
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "QIT_RUN_OPENAI_LIVE")}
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
