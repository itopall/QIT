"""Bounded, atomic four-table calendar import. No solver runs in this module."""
from __future__ import annotations

import csv
import io
import json
import re
import stat
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import get_column_letter, coordinate_from_string, column_index_from_string

from qit_solver.business.workforce import normalize_label
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import MAX_SAFE_TIME, MAX_AVAILABLE, MAX_MAINTENANCE

HEADERS = {
    "machines": ("name",),
    "jobs": ("name", "processing_times", "eligible_machines", "release_time", "due_date"),
    "calendar": ("machine_id", "window_type", "start", "end"),
    "metadata": ("schema_version", "horizon", "time_unit"),
}
ROW_LIMITS = {"machines": 128, "jobs": 128, "calendar": 2048, "metadata": 1}
FILE_LIMIT = 2_000_000
BODY_LIMIT = 5_000_000
ZIP_TOTAL_LIMIT = 12_000_000
ZIP_MEMBER_LIMIT = 8_000_000
ZIP_MEMBERS_LIMIT = 128
ZIP_RATIO_LIMIT = 200
CELL_LIMIT = 8976
CELL_TEXT_LIMIT = 4096
TOTAL_TEXT_LIMIT = 2_000_000
CSV_RECORD_LIMIT = 32768
CANONICAL_LIMIT = 2 * 1024 * 1024
INTEGER = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)
MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class V2Error(Exception):
    def __init__(self, code: str, message: str, *, status: int = 422, file: str = "yükleme",
                 sheet: str | None = None, row: int | None = None, column: str | None = None,
                 cell: str | None = None, field: str | None = None):
        super().__init__(message)
        self.code, self.status = code, status
        self.issue = {"code": code, "source": f"{file}:{sheet}" if sheet else file,
                      "file": file, "sheet": sheet, "row": row,
                      "column": column, "cell": cell, "field": field, "message": message}


def _err(code: str, message: str, where: dict, status: int = 422) -> None:
    raise V2Error(code, message, status=status, **where)


def _integer(value: object, where: dict, *, positive: bool = False, numeric: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        _err("INVALID_IMPORT_CELL", "Kanonik tamsayı bekleniyor.", where)
    token = str(value)
    if numeric and len(token) > 15:
        _err("XLSX_NUMERIC_PRECISION", "15 basamaktan büyük sayısal Excel hücresi kabul edilmez; metin hücresi kullanın.", where)
    if not INTEGER.fullmatch(token) or len(token) > 16 or int(token) > MAX_SAFE_TIME or positive and int(token) == 0:
        _err("INVALID_IMPORT_CELL", "Güvenli aralıkta kanonik tamsayı bekleniyor.", where)
    return int(token)


class Budget:
    def __init__(self):
        self.cells = 0
        self.text = 0

    def cell(self, value: object, where: dict):
        self.cells += 1
        if self.cells > CELL_LIMIT:
            _err("IMPORT_CELL_LIMIT", "Toplam hücre sınırı aşıldı.", where, 413)
        if value is not None:
            size = len(str(value).encode("utf-8"))
            self.text += size
            if size > CELL_TEXT_LIMIT or self.text > TOTAL_TEXT_LIMIT:
                _err("IMPORT_TEXT_LIMIT", "Hücre veya toplam metin sınırı aşıldı.", where, 413)


def _csv_table(data: bytes, kind: str, budget: Budget) -> list[list]:
    name = kind + ".csv"
    try:
        decoded = data.decode("utf-8-sig")
        class Lines:
            def __init__(self, text):
                self.stream = io.StringIO(text, newline="")
                self.record_bytes = 0

            def __iter__(self): return self

            def __next__(self):
                line = self.stream.readline()
                if not line: raise StopIteration
                self.record_bytes += len(line.encode("utf-8"))
                if self.record_bytes > CSV_RECORD_LIMIT:
                    _err("IMPORT_TEXT_LIMIT", "CSV kayıt sınırı aşıldı.", {"file": name}, 413)
                return line

        source = Lines(decoded)
        reader = csv.reader(source, strict=True)
        rows = []
        for values in reader:
            row = len(rows) + 1
            source.record_bytes = 0
            if row > ROW_LIMITS[kind] + 1:
                _err("INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                     "Metadata tam bir veri satırı olmalı." if kind == "metadata" else "Satır sınırı aşıldı.",
                     {"file": name, "row": row}, 422 if kind == "metadata" else 413)
            for col, value in enumerate(values):
                budget.cell(value, {"file": name, "row": row, "column": str(col + 1)})
            rows.append(values)
        return rows
    except (UnicodeDecodeError, csv.Error) as exc:
        raise V2Error("INVALID_IMPORT_SCHEMA", "Geçerli UTF-8/strict CSV bekleniyor.", file=name) from exc


def _zip_table(data: bytes, budget: Budget) -> dict[str, list[list]]:
    filename = "workbook.xlsx"
    try:
        archive = ZipFile(io.BytesIO(data))
        with archive:
            infos = archive.infolist()
            if len(infos) > ZIP_MEMBERS_LIMIT:
                _err("IMPORT_ZIP_LIMIT", "ZIP üye sayısı sınırı aşıldı.", {"file": filename}, 413)
            seen = set()
            total = 0
            members = {}
            for info in infos:
                path = info.filename
                normalized = path.casefold()
                if (not path or path.startswith("/") or "\\" in path or
                    any(part in ("", ".", "..") for part in path.rstrip("/").split("/")) or
                    normalized in seen or info.flag_bits & 1 or
                    stat.S_ISLNK(info.external_attr >> 16)):
                    _err("INVALID_XLSX_ARCHIVE", "Güvensiz veya yinelenen ZIP girdisi.", {"file": filename})
                seen.add(normalized)
                if info.file_size > ZIP_MEMBER_LIMIT or info.file_size > max(info.compress_size, 1) * ZIP_RATIO_LIMIT:
                    _err("IMPORT_ZIP_LIMIT", "ZIP üye boyutu/oranı aşıldı.", {"file": filename}, 413)
                total += info.file_size
                if total > ZIP_TOTAL_LIMIT:
                    _err("IMPORT_ZIP_LIMIT", "ZIP açılmış toplam boyutu aşıldı.", {"file": filename}, 413)
                members[path] = info
            # Read every member with a second byte count and CRC check before XML/openpyxl.
            raw = {}
            total = 0
            for path, info in members.items():
                chunks = []
                size = 0
                with archive.open(info) as stream:
                    while chunk := stream.read(65536):
                        size += len(chunk)
                        total += len(chunk)
                        if size > ZIP_MEMBER_LIMIT or total > ZIP_TOTAL_LIMIT:
                            _err("IMPORT_ZIP_LIMIT", "Gerçek ZIP açılım sınırı aşıldı.", {"file": filename}, 413)
                        chunks.append(chunk)
                if size != info.file_size:
                    _err("INVALID_XLSX_ARCHIVE", "ZIP boyutu tutarsız.", {"file": filename})
                raw[path] = b"".join(chunks)
            workbook = ET.fromstring(raw["xl/workbook.xml"])
            rels = ET.fromstring(raw["xl/_rels/workbook.xml.rels"])
            paths = {r.attrib["Id"]: r.attrib["Target"] for r in rels.findall(PKG_NS + "Relationship")}
            sheets = workbook.find(MAIN_NS + "sheets")
            sheet_paths = {}
            for s in sheets:
                target = paths[s.attrib[REL_NS + "id"]]
                sheet_paths[s.attrib["name"]] = str(PurePosixPath("xl") / target.lstrip("/")) if not target.startswith("/xl/") else target.lstrip("/")
            if set(sheet_paths) != set(HEADERS) or len(sheet_paths) != 4:
                _err("INVALID_IMPORT_SCHEMA", "Tam dört v2 sayfası bekleniyor.", {"file": filename})
            raw_types = {}
            for kind, path in sheet_paths.items():
                root = ET.fromstring(raw[path])
                cell_map = {}
                raw_rows = 0
                for row_node in root.iter(MAIN_NS + "row"):
                    raw_rows += 1
                    row_number = int(row_node.attrib.get("r", raw_rows))
                    if raw_rows > ROW_LIMITS[kind] + 1 or row_number > ROW_LIMITS[kind] + 1:
                        _err("INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                             "Ham sayfa satır sınırı aşıldı.", {"file": filename, "sheet": kind, "row": row_number},
                             422 if kind == "metadata" else 413)
                for cell in root.iter(MAIN_NS + "c"):
                    coord = cell.attrib.get("r", "")
                    col_letters, row_number = coordinate_from_string(coord)
                    if row_number > ROW_LIMITS[kind] + 1 or column_index_from_string(col_letters) > len(HEADERS[kind]):
                        _err("IMPORT_CELL_LIMIT", "Ham sayfa hücresi sınır dışında.", {"file": filename, "sheet": kind, "cell": coord}, 413)
                    if coord in cell_map:
                        _err("INVALID_XLSX_ARCHIVE", "Yinelenen XML hücresi.", {"file": filename, "sheet": kind, "cell": coord})
                    if cell.find(MAIN_NS + "f") is not None:
                        _err("INVALID_IMPORT_CELL", "Formül hücresi kabul edilmez.", {"file": filename, "sheet": kind, "cell": coord})
                    value = cell.find(MAIN_NS + "v")
                    cell_map[coord] = (cell.attrib.get("t", "n"), value.text if value is not None else None)
                raw_types[kind] = cell_map
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
            try:
                result = {}
                for kind in HEADERS:
                    sheet = book[kind]
                    if (sheet.max_row or 0) > ROW_LIMITS[kind] + 1:
                        _err("INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                             "Sayfa satır sınırı aşıldı.", {"file": filename, "sheet": kind},
                             422 if kind == "metadata" else 413)
                    if (sheet.max_column or 0) > len(HEADERS[kind]):
                        _err("IMPORT_CELL_LIMIT", "Sayfa sütun sınırı aşıldı.", {"file": filename, "sheet": kind}, 413)
                    rows = []
                    for row_index, cells in enumerate(sheet.iter_rows(max_col=len(HEADERS[kind])), 1):
                        if row_index > ROW_LIMITS[kind] + 1:
                            _err("IMPORT_ROW_LIMIT", "Sayfa satır sınırı aşıldı.", {"file": filename, "sheet": kind, "row": row_index}, 413)
                        values = []
                        for col_index, cell in enumerate(cells, 1):
                            coord = f"{get_column_letter(col_index)}{row_index}"
                            where = {"file": filename, "sheet": kind, "row": row_index,
                                     "column": get_column_letter(col_index), "cell": coord}
                            typ, token = raw_types[kind].get(coord, ("n", None))
                            if typ not in ("n", "s", "inlineStr") or cell.data_type == "f" or isinstance(cell.value, bool):
                                _err("INVALID_IMPORT_CELL", "Beklenmeyen Excel hücre türü.", where)
                            value = cell.value
                            time_col = (kind == "calendar" and col_index in (3, 4) or
                                        kind == "metadata" and col_index == 2 or
                                        kind == "jobs" and col_index in (4, 5)) and row_index > 1
                            if time_col and value is not None and value != "":
                                if typ == "n":
                                    parsed = _integer(token, where, numeric=True)
                                    if type(value) is not int or value != parsed:
                                        _err("XLSX_NUMERIC_PRECISION", "Excel sayısal değer/token uyuşmuyor.", where)
                                    value = parsed
                                elif not isinstance(value, str):
                                    _err("INVALID_IMPORT_CELL", "Metin tamsayı bekleniyor.", where)
                            budget.cell(value, where)
                            values.append(value)
                        rows.append(values)
                    result[kind] = rows
                return result
            finally:
                book.close()
    except V2Error:
        raise
    except (BadZipFile, KeyError, ValueError, ET.ParseError, OSError, TypeError) as exc:
        raise V2Error("INVALID_XLSX_ARCHIVE", "Geçerli dört sayfalı XLSX bekleniyor.", file=filename) from exc


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Yinelenen JSON anahtarı")
        result[key] = value
    return result


class _JSONInt(str):
    """Preserve the raw JSON number token without admitting quoted strings."""


def _process(tables: dict[str, list[list]], *, excel: bool) -> dict:
    names = {kind: "workbook.xlsx" if excel else kind + ".csv" for kind in HEADERS}
    records = {}
    for kind, headers in HEADERS.items():
        rows = tables[kind]
        if not rows or tuple(rows[0]) != headers:
            _err("INVALID_IMPORT_SCHEMA", "Başlıklar tam ve sıralı olmalı: " + ",".join(headers), {"file": names[kind], "sheet": kind if excel else None, "row": 1})
        if len(rows) - 1 > ROW_LIMITS[kind]:
            _err("IMPORT_ROW_LIMIT", "Satır sınırı aşıldı.", {"file": names[kind], "sheet": kind if excel else None}, 413)
        if kind != "calendar" and (not rows[1:] or kind == "metadata" and len(rows) != 2):
            _err("INVALID_IMPORT_SCHEMA", "Veri satırı sayısı geçersiz.", {"file": names[kind], "sheet": kind if excel else None})
        records[kind] = []
        for line, row in enumerate(rows[1:], 2):
            if len(row) != len(headers) or all(v is None or v == "" for v in row):
                _err("INVALID_IMPORT_SCHEMA", "Sütun sayısı veya boş satır geçersiz.", {"file": names[kind], "sheet": kind if excel else None, "row": line})
            records[kind].append(dict(zip(headers, row), _row=line))
    machine_names, job_names = [], []
    for kind, output in (("machines", machine_names), ("jobs", job_names)):
        seen = set()
        for row in records[kind]:
            value = row["name"]
            where = {"file": names[kind], "sheet": kind if excel else None, "row": row["_row"], "column": "name", "field": "name"}
            if not isinstance(value, str) or not value.strip() or "," in value or "|" in value or value.lstrip().startswith(("=", "+", "-", "@")):
                _err("INVALID_IMPORT_CELL", "Geçersiz kimlik.", where)
            value = value.strip()
            if normalize_label(value) in seen:
                _err("INVALID_IMPORT_CELL", "Yinelenen kimlik.", where)
            seen.add(normalize_label(value)); output.append(value)
            row["name"] = value
    known = set(machine_names)
    durations, eligibility, releases, dues = {}, {}, {}, {}
    for row in records["jobs"]:
        job = row["name"]
        where = {"file": names["jobs"], "sheet": "jobs" if excel else None, "row": row["_row"]}
        machines = row["eligible_machines"]
        if not isinstance(machines, str):
            _err("INVALID_IMPORT_CELL", "Uygun makine listesi metin olmalı.", dict(where, column="eligible_machines"))
        eligible = [m.strip() for m in machines.split(",")]
        if not eligible or any(not m or m not in known for m in eligible) or len(set(eligible)) != len(eligible):
            _err("INVALID_IMPORT_CELL", "Uygun makine listesi geçersiz.", dict(where, column="eligible_machines"))
        duration_raw = row["processing_times"]
        if not isinstance(duration_raw, str):
            _err("INVALID_IMPORT_CELL", "İşlem süreleri JSON metni olmalı.", dict(where, column="processing_times"))
        try:
            parsed = json.loads(duration_raw, object_pairs_hook=_pairs,
                                parse_int=_JSONInt,
                                parse_float=lambda _: (_ for _ in ()).throw(ValueError("Kesirli sayı")),
                                parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite sayı")))
        except (ValueError, TypeError) as exc:
            raise V2Error("INVALID_IMPORT_CELL", str(exc), file=where["file"], sheet=where["sheet"], row=where["row"], column="processing_times", field="processing_times") from exc
        if not isinstance(parsed, dict) or set(parsed) != set(eligible):
            _err("INVALID_IMPORT_CELL", "İşlem süreleri uygun makinelerle eşleşmeli ve güvenli tamsayı olmalı.", dict(where, column="processing_times"))
        if any(type(v) is not _JSONInt for v in parsed.values()):
            _err("INVALID_IMPORT_CELL", "İşlem süreleri JSON tamsayı token'ı olmalı.", dict(where, column="processing_times"))
        durations[job] = {m: _integer(parsed[m], dict(where, column="processing_times", field="processing_times"), positive=True)
                          for m in parsed}
        ordered = [m for m in machine_names if m in eligible]
        if ordered != machine_names:
            eligibility[job] = ordered
        for column, target in (("release_time", releases), ("due_date", dues)):
            value = row[column]
            if value is not None and value != "":
                target[job] = _integer(value, dict(where, column=column, field=column))
    meta = records["metadata"][0]
    for column, expected in (("schema_version", 2),):
        if _integer(meta[column], {"file": names["metadata"], "sheet": "metadata" if excel else None, "row": 2, "column": column}) != expected:
            _err("INVALID_IMPORT_SCHEMA", "schema_version=2 gerekli.", {"file": names["metadata"], "row": 2, "column": column})
    horizon = _integer(meta["horizon"], {"file": names["metadata"], "sheet": "metadata" if excel else None, "row": 2, "column": "horizon"}, positive=True)
    if meta["time_unit"] != "minute":
        _err("INVALID_IMPORT_CELL", "time_unit yalnız minute olabilir.", {"file": names["metadata"], "row": 2, "column": "time_unit"})
    calendars = {m: {"available": [], "maintenance": []} for m in machine_names}
    calendar_sources = {m: {"available": [], "maintenance": []} for m in machine_names}
    previous = {}
    maintenance_rows = []
    for row in records["calendar"]:
        m, kind = row["machine_id"], row["window_type"]
        where = {"file": names["calendar"], "sheet": "calendar" if excel else None, "row": row["_row"]}
        if m not in known or kind not in ("available", "maintenance"):
            _err("INVALID_IMPORT_CELL", "Bilinmeyen makine veya pencere türü.", dict(where, column="machine_id" if m not in known else "window_type"))
        start = _integer(row["start"], dict(where, column="start"))
        end = _integer(row["end"], dict(where, column="end"))
        prior = previous.get((m, kind))
        if not start < end <= horizon or prior is not None and start < prior[0]:
            detail = f" Önceki çelişen satır: {prior[1]}." if prior is not None and start < prior[0] else ""
            _err("INVALID_IMPORT_CELL", "Aralık sırasız, çakışan veya ufuk dışında." + detail,
                 dict(where, column="end" if end > horizon else "start"))
        previous[m, kind] = (end, row["_row"])
        calendars[m][kind].append([start, end])
        calendar_sources[m][kind].append(row["_row"])
        if kind == "maintenance": maintenance_rows.append((m, start, end, row["_row"]))
    for m, start, end, line in maintenance_rows:
        if not any(a <= start < end <= b for a, b in calendars[m]["available"]):
            _err("INVALID_IMPORT_CELL", "Bakım tek available aralığında olmalı.",
                 {"file": names["calendar"], "sheet": "calendar" if excel else None,
                  "row": line, "column": "start", "field": "calendar"})
    raw = {"problem_id": "web-local", "problem_type": "parallel_machine_scheduling",
           "machines": machine_names, "jobs": job_names, "processing_times": durations,
           "machine_calendars": calendars, "horizon": horizon, "time_unit": "minute"}
    if eligibility: raw["job_eligibility"] = eligibility
    if releases: raw["release_times"] = releases
    if dues: raw["due_dates"] = dues
    try:
        canonical = parse_problem_dict(raw).to_dict()
    except Exception as exc:
        if "exceeds limit" in str(exc):
            for machine, kinds in calendars.items():
                for kind, limit in (("available", MAX_AVAILABLE), ("maintenance", MAX_MAINTENANCE)):
                    if len(kinds[kind]) > limit:
                        _err("INVALID_IMPORT_CELL", f"{machine} için {kind} aralık sınırı {limit}; {limit + 1}. kayıt kabul edilmez.",
                             {"file": names["calendar"], "sheet": "calendar" if excel else None,
                              "row": calendar_sources[machine][kind][limit], "column": "end", "field": "calendar"})
        _err("INVALID_IMPORT_CELL", str(exc), {"file": "calendar.csv" if not excel else "workbook.xlsx"})
    return {"valid": True, "schema_version": 2, "canonical_problem": canonical,
            "machines": [{"name": m} for m in machine_names],
            "jobs": [{"name": j, "processing_times": durations[j], "eligible_machines": eligibility.get(j, machine_names),
                      "release_time": releases.get(j), "due_date": dues.get(j)} for j in job_names],
            "issues": [], "counts": {"machines": len(machine_names), "jobs": len(job_names),
                                    "calendar": len(records["calendar"])}}


def import_v2(files: dict[str, tuple[str, bytes]]) -> dict:
    budget = Budget()
    if set(files) == {"workbook"}:
        name, data = files["workbook"]
        if not name.lower().endswith(".xlsx"):
            _err("INVALID_IMPORT", "XLSX uzantısı gerekli.", {"file": name}, 400)
        if len(data) > FILE_LIMIT:
            _err("IMPORT_ZIP_LIMIT", "Sıkıştırılmış XLSX sınırı aşıldı.", {"file": name}, 413)
        return _process(_zip_table(data, budget), excel=True)
    if set(files) != set(HEADERS):
        _err("INVALID_IMPORT", "Tam dört CSV dosyası gerekli.", {"file": "yükleme"}, 400)
    tables = {}
    for kind in HEADERS:
        name, data = files[kind]
        if name != kind + ".csv":
            _err("INVALID_IMPORT", "Dosya adı tablo adıyla eşleşmeli.", {"file": name}, 400)
        if len(data) > FILE_LIMIT:
            _err("IMPORT_FILE_LIMIT", "Dosya sınırı aşıldı.", {"file": name}, 413)
        tables[kind] = _csv_table(data, kind, budget)
    return _process(tables, excel=False)


def template_bytes_v2(kind: str) -> bytes:
    examples = {
        "machines": [("M1",), ("M2",)],
        "jobs": [("J1", '{"M1":2,"M2":3}', "M1,M2", "0", "8")],
        "calendar": [("M1", "available", "0", "10"), ("M1", "maintenance", "4", "5"),
                     ("M2", "available", "0", "10")],
        "metadata": [("2", "10", "minute")],
    }
    if kind in HEADERS:
        out = io.StringIO(newline="")
        writer = csv.writer(out, lineterminator="\r\n")
        writer.writerow(HEADERS[kind]); writer.writerows(examples[kind])
        return ("\ufeff" + out.getvalue()).encode("utf-8")
    if kind == "excel":
        book = Workbook(); book.remove(book.active)
        for name in HEADERS:
            sheet = book.create_sheet(name)
            sheet.append(HEADERS[name])
            for row in examples[name]:
                sheet.append(row)
        out = io.BytesIO(); book.save(out)
        return out.getvalue()
    raise ValueError("Unknown v2 template")
