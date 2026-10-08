"""Real Chrome acceptance of the two guided local workflows."""
from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports' / 'task23_browser_evidence.json'
URL = 'http://127.0.0.1:8765'


def main():
    evidence = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True)
        page = browser.new_page(accept_downloads=True, viewport={'width': 1280, 'height': 900})
        responses = []
        page.on('response', lambda r: responses.append({'path': r.url.replace(URL, ''), 'status': r.status}) if '/v1/' in r.url else None)
        page.goto(URL)
        assert page.title()
        for family, card in [('workforce', 'workforce'), ('production', 'production')]:
            page.locator(f'[data-workflow="{card}"]').click()
            page.locator('#example').click()
            page.locator('#validate').click()
            page.locator('#solve').wait_for(state='visible')
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.get_by_text('Çözüm tamamlandı: doğrulandı.').wait_for()
            assert 'VALID' in page.locator('#result').inner_text()
            if family == 'production':
                assert page.locator('.gantt-block').count() > 0
            else:
                page.get_by_text('Gelişmiş karar araçları').click()
            page.locator('#compare-solvers').click()
            page.get_by_text('Çözücü Karşılaştırması').wait_for()
            if family == 'workforce':
                page.locator('#scenario-target').select_option('Ahmet')
                page.locator('#scenario-capacity').fill('1')
            else:
                page.locator('#scenario-target').select_option('CNC-1')
            page.locator('#run-scenario').click()
            page.get_by_text('Senaryo Etkisi').wait_for()
            with page.expect_download() as download_info:
                page.locator('#export-json').click()
            download = download_info.value
            export = ROOT / 'reports' / f'task23_{family}_export.json'
            download.save_as(export)
            packet = json.loads(export.read_text())
            assert packet['analysis']['validation_status'] == 'VALID'
            assert packet['result']['validation_status'] == 'VALID'
            screenshot = ROOT / 'reports' / f'task23_{family}_browser.png'
            page.screenshot(path=str(screenshot), full_page=True)
            evidence[family] = {'http': responses[:], 'validation': packet['analysis']['validation_status'], 'objective': packet['analysis']['objective_value'], 'scenario': page.locator('#scenario-output').inner_text(), 'screenshot': screenshot.name, 'export': export.name}
            responses.clear()
        page.locator('[data-workflow="advanced"]').click()
        page.locator('#example').click()
        page.locator('#validate').click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator('#solver-details summary').click()
        methods = {}
        for method, label in [('classical_heuristic', 'Klasik Sezgisel'), ('exact_reference', 'Kesin Çözüm')]:
            page.locator('#solver').select_option(method)
            with page.expect_response(lambda r: r.url.endswith('/v1/decision/solve')) as response_info:
                page.locator('#solve').click()
            page.get_by_text('Çözüm tamamlandı: doğrulandı.').wait_for()
            assert label in page.locator('#result').inner_text()
            methods[method] = {'http': response_info.value.status, 'validation': 'VALID'}
        evidence['solver_selection'] = methods
        browser.close()
    OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
