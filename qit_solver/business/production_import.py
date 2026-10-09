"""Bounded, untrusted scheduling CSV/XLSX preview; solving stays in the decision API."""
from __future__ import annotations

import csv
import json
import math
from io import BytesIO, StringIO
from pathlib import Path

from openpyxl import Workbook

from qit_solver.business.import_files import (
    ImportError, MAX_CELL_LENGTH, MAX_ROWS, _csv_rows, _excel_rows, _safe_name, issue,
)
from qit_solver.business.workforce import normalize_label
from qit_solver.intake import intake

HEADERS = {'machines': ('name',), 'jobs': ('name', 'processing_times', 'eligible_machines')}
EXAMPLES = {
    'machines': [('CNC-1',), ('CNC-2',), ('Lazer-1',)],
    'jobs': [
        ('Parça-A', '{"Lazer-1":9}', 'Lazer-1'),
        ('Parça-B', '{"CNC-1":6,"CNC-2":6}', 'CNC-1,CNC-2'),
        ('Parça-C', '{"CNC-1":4,"CNC-2":4}', 'CNC-1,CNC-2'),
    ],
}


def _pairs(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _table(rows: list[list], kind: str, filename: str) -> tuple[list[dict], list[dict]]:
    headers = HEADERS[kind]
    if rows and any(str(cell).lower() in {'calendar', 'metadata', 'schema_version', 'horizon', 'time_unit', 'release_time', 'due_date', 'machine_calendars'} for cell in rows[0]):
        return [], [issue(filename, 1, None, 'UNSUPPORTED_CALENDAR_INPUT: takvimli CSV v2 henüz desteklenmiyor.')]
    if not rows or tuple(rows[0]) != headers:
        return [], [issue(filename, 1, None, 'Başlıklar tam ve sırayla şu alanlar olmalıdır: ' + ', '.join(headers) + '.')]
    errors = []
    output = []
    seen = set()
    if len(rows) - 1 > MAX_ROWS:
        errors.append(issue(filename, None, None, 'En fazla 100 veri satırı kabul edilir.'))
    for index, values in enumerate(rows[1:], 2):
        before = len(errors)
        if len(values) != len(headers):
            errors.append(issue(filename, index, None, f'{len(headers)} sütun bekleniyor; {len(values)} bulundu.'))
            continue
        record = {}
        for column, value in zip(headers, values):
            if value is None or isinstance(value, str) and not value.strip():
                errors.append(issue(filename, index, column, 'Zorunlu alan boş.'))
            elif not isinstance(value, str) or len(value) > MAX_CELL_LENGTH:
                errors.append(issue(filename, index, column, 'Metin bekleniyor; hücre en fazla 500 karakter olabilir.'))
            elif value.lstrip().startswith(('=', '+', '-', '@')):
                errors.append(issue(filename, index, column, 'Formül gibi yorumlanabilecek metin kabul edilmez.'))
            else:
                record[column] = value.strip()
        name = record.get('name')
        if name:
            if ',' in name or '|' in name:
                errors.append(issue(filename, index, 'name', 'Ad virgül veya dikey çizgi içeremez.'))
            key = normalize_label(name)
            if key in seen:
                errors.append(issue(filename, index, 'name', 'Yinelenen ad.'))
            seen.add(key)
        if kind == 'jobs':
            if 'eligible_machines' in record:
                machines = [x.strip() for x in record['eligible_machines'].split(',')]
                if not all(machines) or len({normalize_label(x) for x in machines}) != len(machines):
                    errors.append(issue(filename, index, 'eligible_machines', 'Uygun makine listesi boş veya yinelenen ad içeriyor.'))
                elif any(x.lstrip().startswith(('=', '+', '-', '@')) for x in machines):
                    errors.append(issue(filename, index, 'eligible_machines', 'Formül gibi yorumlanabilecek metin kabul edilmez.'))
                record['eligible_machines'] = machines
            if 'processing_times' in record:
                try:
                    durations = json.loads(record['processing_times'], object_pairs_hook=_pairs,
                                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
                    if not isinstance(durations, dict) or not durations or any(
                        not isinstance(k, str) or not k or type(v) not in (float, int) or
                        not math.isfinite(v) or v <= 0 for k, v in durations.items()
                    ):
                        raise ValueError('invalid durations')
                    record['processing_times'] = durations
                except (ValueError, TypeError, OverflowError):
                    errors.append(issue(filename, index, 'processing_times', 'İşlem süreleri pozitif ve sonlu sayılardan oluşan geçerli JSON nesnesi olmalıdır.'))
        if len(record) == len(headers) and len(errors) == before:
            record['_row'] = index
            output.append(record)
    if not output:
        errors.append(issue(filename, None, None, 'En az bir veri satırı gereklidir.'))
    return output, errors


def import_production(*, machines: tuple[str, bytes] | None = None, jobs: tuple[str, bytes] | None = None,
                      workbook: tuple[str, bytes] | None = None) -> dict:
    if (workbook is None) == (machines is None or jobs is None) or workbook is not None and (machines is not None or jobs is not None):
        raise ImportError([issue('yükleme', None, None, 'İki CSV dosyası veya tek Excel dosyası seçin.')])
    if workbook is not None:
        filename, data = workbook
        filename = _safe_name(filename)
        if Path(filename).suffix.lower() != '.xlsx':
            raise ImportError([issue(filename, None, None, 'Yalnızca .xlsx desteklenir.')])
        tables = _excel_rows(data, filename, HEADERS)
        names = {kind: f'{filename}/{kind}' for kind in HEADERS}
    else:
        tables, names = {}, {}
        for kind, file in (('machines', machines), ('jobs', jobs)):
            filename, data = file
            filename = _safe_name(filename)
            if Path(filename).suffix.lower() != '.csv':
                raise ImportError([issue(filename, None, None, 'Yalnızca .csv desteklenir.')])
            tables[kind] = _csv_rows(data, filename)
            names[kind] = filename
    parsed = {kind: _table(tables[kind], kind, names[kind]) for kind in HEADERS}
    machines_out, jobs_out = parsed['machines'][0], parsed['jobs'][0]
    errors = parsed['machines'][1] + parsed['jobs'][1]
    known = {row['name'] for row in machines_out}
    machine_order = [row['name'] for row in machines_out]
    for job in jobs_out:
        row_number = job['_row']
        for machine in job['eligible_machines']:
            if machine not in known:
                errors.append(issue(names['jobs'], row_number, 'eligible_machines', f'Tanımlanmamış makine: {machine}.'))
        if set(job['processing_times']) != set(job['eligible_machines']):
            errors.append(issue(names['jobs'], row_number, 'processing_times', 'İşlem süreleri uygun makinelerle tam eşleşmelidir.'))
        else:
            job['eligible_machines'] = [machine for machine in machine_order if machine in job['eligible_machines']]
    if not errors:
        raw = {'problem_id': 'web-local', 'problem_kind': 'parallel_machine_scheduling', 'objective': 'makespan',
               'jobs': [x['name'] for x in jobs_out], 'machines': [x['name'] for x in machines_out],
               'processing_times': {x['name']: x['processing_times'] for x in jobs_out}}
        eligibility = {x['name']: x['eligible_machines'] for x in jobs_out if x['eligible_machines'] != raw['machines']}
        if eligibility:
            raw['job_eligibility'] = eligibility
        model = intake(raw, strict=True)
        if model.status != 'READY':
            errors.append(issue('üretim modeli', None, None, 'Veriler mevcut çizelgeleme modeli için geçersiz.'))
    for row in machines_out + jobs_out:
        row.pop('_row', None)
    return {'valid': not errors, 'machines': machines_out, 'jobs': jobs_out, 'issues': errors,
            'counts': {'machines': len(machines_out), 'jobs': len(jobs_out)}}


def template_bytes(kind: str) -> bytes:
    if kind in HEADERS:
        output = StringIO(newline='')
        writer = csv.writer(output, lineterminator='\r\n')
        writer.writerow(HEADERS[kind])
        writer.writerows(EXAMPLES[kind])
        return ('\ufeff' + output.getvalue()).encode('utf-8')
    if kind == 'excel':
        book = Workbook()
        book.remove(book.active)
        for name in HEADERS:
            sheet = book.create_sheet(name)
            sheet.append(HEADERS[name])
            for row in EXAMPLES[name]:
                sheet.append(row)
            sheet.freeze_panes = 'A2'
            for column, width in {'A': 23, 'B': 44, 'C': 28}.items():
                sheet.column_dimensions[column].width = width
        output = BytesIO()
        book.save(output)
        return output.getvalue()
    raise ValueError('Unknown template')
