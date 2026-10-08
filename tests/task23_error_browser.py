"""Real Chrome and HTTP error/recovery smoke on a supervised local server."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PYTHON = os.environ.get('QIT_TASK23_PYTHON', sys.executable)
BASE = 'http://127.0.0.1:8768'


def start(extra=None):
    env = os.environ.copy()
    env.update(extra or {})
    proc = subprocess.Popen([PYTHON, 'scripts/start_local.py', '--port', '8768'], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(100):
        try:
            with urlopen(BASE + '/health', timeout=.2) as response:
                if response.status == 200:
                    return proc
        except Exception:
            time.sleep(.05)
    raise RuntimeError('server did not start')


def stop(proc):
    proc.send_signal(signal.SIGINT)
    proc.wait(timeout=10)


def setup(page):
    page.goto(BASE)
    page.locator('[data-workflow="advanced"]').click()
    page.locator('#example').click()
    page.locator('#validate').click()
    page.wait_for_function("!document.querySelector('#solve').disabled")


def solve(page):
    with page.expect_response(lambda r: r.url.endswith('/v1/decision/solve')) as info:
        page.locator('#solve').click()
    response = info.value
    page.wait_for_function("!document.querySelector('#validate').disabled")
    return response.status, page.locator('#work-status').inner_text(), page.locator('#result').inner_text()


def main():
    record = {}
    server = start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True)
            page = browser.new_page()
            setup(page)
            record['baseline'] = solve(page)
            assert record['baseline'][0] == 200 and 'VALID' in record['baseline'][2]
            page.locator('#scenario-capacity').fill('0')
            with page.expect_response(lambda r: r.url.endswith('/v1/decision/scenario')) as infeasible_info:
                page.locator('#run-scenario').click()
            page.get_by_text('Bu senaryoda geçerli çözüm bulunamadı.').wait_for()
            record['infeasible'] = {'http': infeasible_info.value.status, 'message': page.locator('#scenario-output').inner_text(), 'baseline_retained': 'VALID' in page.locator('#result').inner_text()}
            assert record['infeasible']['baseline_retained']
            page.locator('#scenario-capacity').fill('2')
            with page.expect_response(lambda r: r.url.endswith('/v1/decision/scenario')) as feasible_info:
                page.locator('#run-scenario').click()
            page.get_by_text('Yeni plan uygulanabilir.').wait_for()
            record['infeasible_retry'] = feasible_info.value.status
            assert record['infeasible_retry'] == 200
            # Invalid field in the browser must clear the prior successful result.
            page.locator('#capacities input').first.fill('-1')
            assert 'VALID' not in page.locator('#result').inner_text()
            with page.expect_response(lambda r: r.url.endswith('/v1/model')) as invalid_info:
                page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#work-status').textContent.includes('doğrulanıyor')")
            assert page.locator('#solve').is_disabled()
            record['invalid'] = {'http': invalid_info.value.status, 'model_status': invalid_info.value.json()['status'], 'message': page.locator('#work-status').inner_text(), 'stale_result': 'VALID' in page.locator('#result').inner_text()}
            page.locator('#example').click()
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            stop(server)
            server = None
            page.locator('#solve').click()
            page.wait_for_function("document.querySelector('#work-status').textContent.includes('bağlanılamadı')")
            record['disconnect'] = {'message': page.locator('#work-status').inner_text(), 'stale_result': 'VALID' in page.locator('#result').inner_text()}
            assert not record['disconnect']['stale_result'] and page.locator('#solve').is_enabled()
            server = start()
            record['disconnect_recovery'] = solve(page)
            assert record['disconnect_recovery'][0] == 200
            stop(server)
            server = start({'QIT_HTTP_SOLVER_TIMEOUT_SECONDS': '0.001'})
            record['timeout'] = solve(page)
            assert record['timeout'][0] == 504 and 'VALID' not in record['timeout'][2] and page.locator('#solve').is_enabled()
            stop(server)
            server = start({'QIT_HTTP_SOLVER_MAX_ACTIVE': '1'})
            record['timeout_recovery'] = solve(page)[0]
            assert record['timeout_recovery'] == 200
            payload = {'problem': json.loads((ROOT/'reports/task23_workforce_export.json').read_text())['problem'], 'solver': 'exact_reference'}
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(requests.post, BASE+'/v1/decision/solve', json=payload, timeout=10)
                time.sleep(.03)
                record['capacity'] = solve(page)
                holder = future.result()
            record['capacity_holder'] = holder.status_code
            assert record['capacity'][0] == 503 and 'VALID' not in record['capacity'][2]
            record['capacity_recovery'] = solve(page)
            assert record['capacity_recovery'][0] == 200
            browser.close()
    finally:
        if server is not None:
            stop(server)
    (ROOT/'reports/task23_error_evidence.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
