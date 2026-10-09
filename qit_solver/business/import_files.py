"""Strict, bounded workforce CSV/XLSX import. No solver runs here."""
from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
import math
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook

from qit_solver.business.workforce import WorkforceInputError, build_workforce_model, normalize_label

HEADERS = {
    'employees': ('name', 'capacity', 'hourly_cost', 'skills'),
    'tasks': ('name', 'duration_hours', 'required_skill'),
}
EXAMPLES = {
    'employees': [
        ('Ahmet', 2, 300, 'Montaj, Paketleme'),
        ('Mehmet', 2, 250, 'Sevkiyat, Paketleme'),
        ('Ayşe', 2, 350, 'Kalite Kontrol, Paketleme'),
    ],
    'tasks': [
        ('Montaj', 2, 'Montaj'),
        ('Paketleme', 1, 'Paketleme'),
        ('Kalite Kontrol', 1.5, 'Kalite Kontrol'),
        ('Sevkiyat', 1, 'Sevkiyat'),
    ],
}
MAX_FILE_BYTES = 1_000_000
MAX_ZIP_BYTES = 5_000_000
MAX_ROWS = 100
MAX_CELL_LENGTH = 500


class ImportError(ValueError):
    def __init__(self, issues: list[dict]):
        super().__init__(issues[0]['message'])
        self.issues = issues


def issue(filename: str, row: int | None, column: str | None, reason: str) -> dict:
    location = filename
    if row is not None:
        location += f', satır {row}'
    if column:
        location += f', sütun {column}'
    return {'file': filename, 'row': row, 'column': column, 'message': f'{location}: {reason}'}


def _safe_name(filename: str) -> str:
    name = Path(filename).name[:100]
    return name or 'dosya'


def _size(data: bytes, filename: str) -> None:
    if len(data) > MAX_FILE_BYTES:
        raise ImportError([issue(filename, None, None, 'Dosya boyutu 1 MB sınırını aşıyor.')])


def _csv_rows(data: bytes, filename: str) -> list[list]:
    _size(data, filename)
    try:
        text = data.decode('utf-8-sig')
        return list(csv.reader(StringIO(text, newline=''), strict=True))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ImportError([issue(filename, None, None, 'CSV UTF-8 kodlamasında ve geçerli biçimde olmalıdır.')]) from exc


def _excel_rows(data: bytes, filename: str, headers: dict = HEADERS) -> dict[str, list[list]]:
    _size(data, filename)
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 200 or sum(x.file_size for x in entries) > MAX_ZIP_BYTES or any(x.file_size > MAX_ZIP_BYTES or x.compress_size == 0 and x.file_size for x in entries):
                raise ImportError([issue(filename, None, None, 'Excel içerik boyutu veya hücre sınırı aşıldı.')])
            if any(x.file_size > max(x.compress_size, 1) * 200 for x in entries):
                raise ImportError([issue(filename, None, None, 'Excel sıkıştırma oranı güvenli sınırı aşıyor.')])
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            if set(book.sheetnames) & {'calendar', 'metadata'}:
                raise ImportError([issue(filename, None, None, 'UNSUPPORTED_CALENDAR_INPUT: takvimli XLSX v2 henüz desteklenmiyor.')])
            if set(book.sheetnames) != set(headers):
                raise ImportError([issue(filename, None, None, 'Excel yalnızca ' + ' ve '.join(headers) + ' sayfalarını içermelidir.')])
            result = {}
            for kind in headers:
                sheet = book[kind]
                if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > len(headers[kind]):
                    raise ImportError([issue(f'{filename}/{kind}', None, None, 'Satır veya sütun sınırı aşıldı.')])
                rows = []
                for cells in sheet.iter_rows():
                    if len(rows) > MAX_ROWS:
                        raise ImportError([issue(f'{filename}/{kind}', None, None, 'En fazla 100 veri satırı kabul edilir.')])
                    row = []
                    for cell in cells:
                        if cell.data_type == 'f':
                            raise ImportError([issue(f'{filename}/{kind}', cell.row, cell.column_letter, 'Excel formülü kabul edilmez.')])
                        if cell.data_type not in ('n', 's', 'inlineStr') or isinstance(cell.value, bool):
                            raise ImportError([issue(f'{filename}/{kind}', cell.row, cell.column_letter, 'Beklenmeyen hücre türü.')])
                        row.append(cell.value)
                    rows.append(row)
                result[kind] = rows
            return result
        finally:
            book.close()
    except ImportError:
        raise
    except Exception as exc:
        raise ImportError([issue(filename, None, None, 'Geçerli bir .xlsx dosyası değil.')]) from exc


def _parse_table(rows: list[list], kind: str, filename: str) -> tuple[list[dict], list[dict]]:
    headers = HEADERS[kind]
    issues: list[dict] = []
    output: list[dict] = []
    if not rows or tuple(rows[0]) != headers:
        return [], [issue(filename, 1, None, 'Başlıklar tam ve sırayla şu alanlar olmalıdır: ' + ', '.join(headers) + '.')]
    if len(rows) - 1 > MAX_ROWS:
        issues.append(issue(filename, None, None, 'En fazla 100 veri satırı kabul edilir.'))
    seen: set[str] = set()
    for index, values in enumerate(rows[1:], 2):
        if not any(value is not None and str(value).strip() for value in values):
            issues.append(issue(filename, index, None, 'Boş veri satırı kabul edilmez.'))
            continue
        if len(values) != len(headers):
            issues.append(issue(filename, index, None, f'{len(headers)} sütun bekleniyor; {len(values)} bulundu.'))
            continue
        record = {}
        for column, value in zip(headers, values):
            if value is None or isinstance(value, str) and not value.strip():
                issues.append(issue(filename, index, column, 'Zorunlu alan boş.'))
                continue
            if isinstance(value, str) and len(value) > MAX_CELL_LENGTH:
                issues.append(issue(filename, index, column, 'Hücre 500 karakter sınırını aşıyor.'))
                continue
            if column in ('name', 'skills', 'required_skill'):
                if not isinstance(value, str):
                    issues.append(issue(filename, index, column, 'Metin bekleniyor.'))
                    continue
                if value.lstrip().startswith(('=', '+', '-', '@')):
                    issues.append(issue(filename, index, column, 'Formül gibi yorumlanabilecek metin kabul edilmez.'))
                    continue
                record[column] = value.strip()
            else:
                try:
                    number = Decimal(str(value))
                    if not number.is_finite() or number < 0 or column == 'duration_hours' and number <= 0 or column == 'capacity' and (number > 10000 or number != number.to_integral_value()):
                        raise InvalidOperation
                    record[column] = int(number) if column == 'capacity' else float(number)
                    if not math.isfinite(record[column]):
                        raise InvalidOperation
                except (InvalidOperation, ValueError, OverflowError):
                    issues.append(issue(filename, index, column, 'Geçerli, sonlu ve izin verilen aralıkta bir sayı girin.'))
        if 'name' in record:
            key = normalize_label(record['name'])
            if key in seen:
                issues.append(issue(filename, index, 'name', 'Yinelenen ad.'))
            seen.add(key)
        if kind == 'employees' and 'skills' in record:
            skills = [x.strip() for x in record['skills'].split(',')]
            if not all(skills) or len(skills) > 50 or any(x.lstrip().startswith(('=', '+', '-', '@')) for x in skills) or len({normalize_label(x) for x in skills}) != len(skills):
                issues.append(issue(filename, index, 'skills', 'Yetkinlikler virgülle ayrılmış, boş ve yinelenmeyen metinler olmalıdır.'))
            record['skills'] = skills
        if len(record) == len(headers):
            output.append(record)
    if not output:
        issues.append(issue(filename, None, None, 'En az bir veri satırı gereklidir.'))
    return output, issues


def import_workforce(*, employees: tuple[str, bytes] | None = None, tasks: tuple[str, bytes] | None = None,
                     workbook: tuple[str, bytes] | None = None) -> dict:
    if workbook is not None and (employees is not None or tasks is not None) or workbook is None and (employees is None or tasks is None):
        raise ImportError([issue('yükleme', None, None, 'İki CSV dosyası veya tek Excel dosyası seçin.')])
    if workbook is not None:
        filename, data = workbook
        filename = _safe_name(filename)
        if Path(filename).suffix.lower() != '.xlsx':
            raise ImportError([issue(filename, None, None, 'Yalnızca .xlsx desteklenir.')])
        tables = _excel_rows(data, filename)
        names = {kind: f'{filename}/{kind}' for kind in HEADERS}
    else:
        tables = {}
        names = {}
        for kind, file in (('employees', employees), ('tasks', tasks)):
            filename, data = file
            filename = _safe_name(filename)
            if Path(filename).suffix.lower() != '.csv':
                raise ImportError([issue(filename, None, None, 'Yalnızca .csv desteklenir.')])
            tables[kind] = _csv_rows(data, filename)
            names[kind] = filename
    parsed = {kind: _parse_table(tables[kind], kind, names[kind]) for kind in HEADERS}
    facts = {'currency': 'TL', 'employees': parsed['employees'][0], 'tasks': parsed['tasks'][0]}
    issues = parsed['employees'][1] + parsed['tasks'][1]
    if not issues:
        try:
            build_workforce_model(facts)
        except WorkforceInputError as exc:
            issues.append(issue('işletme modeli', None, None, str(exc)))
    return {'valid': not issues, 'facts': facts if not issues else None,
            'employees': parsed['employees'][0], 'tasks': parsed['tasks'][0], 'issues': issues,
            'counts': {'employees': len(parsed['employees'][0]), 'tasks': len(parsed['tasks'][0])}}


def template_bytes(kind: str) -> bytes:
    if kind in HEADERS:
        buffer = StringIO(newline='')
        writer = csv.writer(buffer, lineterminator='\r\n')
        writer.writerow(HEADERS[kind])
        writer.writerows(EXAMPLES[kind])
        return ('\ufeff' + buffer.getvalue()).encode('utf-8')
    if kind == 'excel':
        book = Workbook()
        book.remove(book.active)
        for name in HEADERS:
            sheet = book.create_sheet(name)
            sheet.append(HEADERS[name])
            for row in EXAMPLES[name]:
                sheet.append(row)
            sheet.freeze_panes = 'A2'
            for letter, width in zip('ABCD', (23, 19, 20, 38)):
                sheet.column_dimensions[letter].width = width
        buffer = BytesIO()
        book.save(buffer)
        return buffer.getvalue()
    raise ValueError('Unknown template')
