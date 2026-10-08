"""Browser upload acceptance against the running local server."""
from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

from qit_solver.business.production_import import template_bytes as production_template

ROOT = Path(__file__).resolve().parents[1]
URL = 'http://127.0.0.1:8765'


def main():
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        page.goto(URL)
        for family in ('workforce', 'production'):
            page.locator(f'[data-workflow="{family}"]').click()
            page.locator('#entry-import' if family == 'workforce' else '#production-entry-import').click()
            if family == 'workforce':
                files = {'employees': (ROOT/'tests/fixtures/workforce_import/employees.csv').read_bytes(), 'tasks': (ROOT/'tests/fixtures/workforce_import/tasks.csv').read_bytes()}
                workbook = (ROOT/'tests/fixtures/workforce_import/workforce.xlsx').read_bytes()
                inputs = ('#import-employees', '#import-tasks', '#import-workbook', '#import-preview-button', '#import-approve', '#import-status', '#import-preview')
                invalid = {
                    'missing_column': ('employees', b'name,capacity,skills\nA,1,X\n'),
                    'bad_type': ('employees', b'name,capacity,hourly_cost,skills\nA,abc,3,X\n'),
                    'empty': ('employees', b''),
                    'duplicate': ('employees', b'name,capacity,hourly_cost,skills\nA,1,3,X\na,1,3,X\n'),
                }
            else:
                files = {'machines': production_template('machines'), 'jobs': production_template('jobs')}
                workbook = production_template('excel')
                inputs = ('#production-machines', '#production-jobs', '#production-workbook', '#production-preview-button', '#production-approve', '#production-import-status', '#production-import-preview')
                invalid = {
                    'missing_column': ('jobs', b'name,processing_times\nA,"{""M"":2}"\n'),
                    'bad_type': ('jobs', b'name,processing_times,eligible_machines\nA,abc,CNC-1\n'),
                    'empty': ('jobs', b''),
                    'duplicate': ('machines', b'name\nCNC-1\ncnc-1\n'),
                }
            first, second, excel, preview, approve, status, details = inputs
            entries = []
            for case in ('valid_csv', 'valid_xlsx', *invalid):
                page.locator(first).set_input_files([])
                page.locator(second).set_input_files([])
                page.locator(excel).set_input_files([])
                if case == 'valid_xlsx':
                    page.locator(excel).set_input_files({'name': 'sample.xlsx', 'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'buffer': workbook})
                else:
                    current = files.copy()
                    if case in invalid:
                        part, data = invalid[case]
                        current[part] = data
                    for selector, data, name in ((first, current[list(files)[0]], list(files)[0]+'.csv'), (second, current[list(files)[1]], list(files)[1]+'.csv')):
                        page.locator(selector).set_input_files({'name': name, 'mimeType': 'text/csv', 'buffer': data})
                with page.expect_response(lambda r: '/import' in r.url) as response_info:
                    page.locator(preview).click()
                response = response_info.value
                page.wait_for_function("selector => !document.querySelector(selector).disabled", arg=preview)
                accepted = page.locator(approve).is_enabled()
                assert accepted == case.startswith('valid'), (family, case, page.locator(status).inner_text())
                if not accepted:
                    assert page.locator(details).inner_text().strip() or page.locator(status).inner_text().strip()
                entries.append({'case': case, 'http': response.status, 'accepted': accepted, 'message': page.locator(details).inner_text()[:250] if not accepted else page.locator(status).inner_text()})
            # Imported data are editable before validation and solving.
            page.locator(first).set_input_files({'name': list(files)[0]+'.csv', 'mimeType': 'text/csv', 'buffer': files[list(files)[0]]})
            page.locator(second).set_input_files({'name': list(files)[1]+'.csv', 'mimeType': 'text/csv', 'buffer': files[list(files)[1]]})
            page.locator(preview).click()
            page.locator(approve).wait_for(state='visible')
            page.wait_for_function("selector => !document.querySelector(selector).disabled", arg=approve)
            page.locator(approve).click()
            field = '#business-employees tbody tr:first-child [data-field="hourly_cost"]' if family == 'workforce' else '#matrix tbody tr:first-child input'
            old = page.locator(field).first.input_value()
            page.locator(field).first.fill('301' if family == 'workforce' else '11')
            page.locator('#validate').click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator('#solve').click()
            page.get_by_text('Çözüm tamamlandı: doğrulandı.').wait_for()
            entries.append({'case': 'edit_after_upload', 'old': old, 'new': page.locator(field).first.input_value(), 'validation': 'VALID'})
            page.screenshot(path=str(ROOT/'reports'/f'task23_{family}_mobile.png'), full_page=True)
            results[family] = entries
        browser.close()
    (ROOT/'reports/task23_import_evidence.json').write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
