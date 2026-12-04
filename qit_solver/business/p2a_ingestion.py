"""Milestone P2-A (TASK_OPT_22A-S1): QITBusinessIngestionV1 core CSV/XLSX/JSON ingestion.

Provides lossless, deterministic, fail-closed business data ingestion into the
canonical Milestone P1 `ResourceAllocationProblem` model without invoking any solver.
"""

from __future__ import annotations

import asyncio
import base64
import csv
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import resource as _os_resource
import signal
import stat
import sys
import threading
from typing import Any, Mapping
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import (
    column_index_from_string,
    coordinate_from_string,
    get_column_letter,
)

from qit_solver.cp_sat import compute_exact_integer_scaling
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.intake import intake
from qit_solver.model import DEFAULT_DROP_OPTION, ResourceAllocationProblem
from qit_solver.oom_priority import prefer_oom_victim
from qit_solver.subprocess_env import child_environment

SCHEMA_VERSION = "QITBusinessIngestionV1"
ACCEPTED_SCHEMA_VERSIONS = frozenset({"QITBusinessIngestionV1", "1", "v1", "V1"})
DEFAULT_PROBLEM_ID = "p2a-business-allocation"
DEFAULT_DROP_ENABLED = True

HASH_DOMAIN_PREFIX = "QIT_BIZ_V1:"
HASH_DOMAIN_BYTES = b"QIT_BIZ_V1:"

MAX_TASKS = 500
MAX_RESOURCES = 100
MAX_COST_ROWS = 50_000
MAX_METADATA_ROWS = 1
ROW_LIMITS: dict[str, int] = {
    "resources": MAX_RESOURCES,
    "tasks": MAX_TASKS,
    "costs": MAX_COST_ROWS,
    "metadata": MAX_METADATA_ROWS,
}

MAX_FILE_BYTES = 5_000_000
MAX_UNCOMPRESSED_XLSX_BYTES = 15_000_000
MAX_ZIP_MEMBER_BYTES = 15_000_000
MAX_ZIP_MEMBERS = 128
MAX_ZIP_RATIO = 200
MAX_CELL_LENGTH = 500
MAX_CELLS = 160_000
MAX_TOTAL_TEXT_BYTES = 15_000_000
CSV_RECORD_LIMIT = 32_768
MAX_SAFE_INT = 9_007_199_254_740_991
MAX_XLSX_NUMERIC_DIGITS = 15
MAX_DECIMAL_PLACES = 8
MAX_SKILLS_PER_ROW = 50
MAX_VALUE_PREVIEW_LENGTH = 32

MANDATORY_TABLES = ("resources", "tasks", "costs")
ALL_TABLES = ("resources", "tasks", "costs", "metadata")

CANONICAL_HEADERS: dict[str, tuple[str, ...]] = {
    "resources": ("resource_id", "capacity", "skills", "min_workload", "max_workload"),
    "tasks": (
        "task_id",
        "workload",
        "required_skills",
        "allow_drop",
        "drop_penalty",
        "eligible_resources",
    ),
    "costs": ("task_id", "resource_id", "cost"),
    "metadata": ("schema_version", "problem_id", "drop_enabled", "drop_option"),
}

REQUIRED_HEADERS: dict[str, tuple[str, ...]] = {
    "resources": ("resource_id", "capacity"),
    "tasks": ("task_id",),
    "costs": ("task_id", "resource_id", "cost"),
    "metadata": (),
}

HEADER_SYNONYMS: dict[str, dict[str, str]] = {
    "resources": {
        "resource_id": "resource_id",
        "resource": "resource_id",
        "id": "resource_id",
        "worker_id": "resource_id",
        "employee_id": "resource_id",
        "kaynak_id": "resource_id",
        "calisan_id": "resource_id",
        "çalışan_id": "resource_id",
        "capacity": "capacity",
        "max_tasks": "capacity",
        "task_capacity": "capacity",
        "kapasite": "capacity",
        "skills": "skills",
        "available_skills": "skills",
        "resource_skills": "skills",
        "beceriler": "skills",
        "yetkinlikler": "skills",
        "min_workload": "min_workload",
        "min_load": "min_workload",
        "resource_min_workload": "min_workload",
        "min_is_yuku": "min_workload",
        "min_iş_yükü": "min_workload",
        "max_workload": "max_workload",
        "max_load": "max_workload",
        "resource_max_workload": "max_workload",
        "max_is_yuku": "max_workload",
        "max_iş_yükü": "max_workload",
    },
    "tasks": {
        "task_id": "task_id",
        "task": "task_id",
        "id": "task_id",
        "job_id": "task_id",
        "gorev_id": "task_id",
        "görev_id": "task_id",
        "is_id": "task_id",
        "iş_id": "task_id",
        "workload": "workload",
        "task_workload": "workload",
        "load": "workload",
        "weight": "workload",
        "is_yuku": "workload",
        "iş_yükü": "workload",
        "required_skills": "required_skills",
        "task_skills": "required_skills",
        "skills_required": "required_skills",
        "gerekli_beceriler": "required_skills",
        "gerekli_yetkinlikler": "required_skills",
        "allow_drop": "allow_drop",
        "droppable": "allow_drop",
        "can_drop": "allow_drop",
        "allow_unassigned": "allow_drop",
        "birakilabilir": "allow_drop",
        "bırakılabilir": "allow_drop",
        "drop_penalty": "drop_penalty",
        "unassigned_penalty": "drop_penalty",
        "penalty": "drop_penalty",
        "birakma_cezasi": "drop_penalty",
        "bırakma_cezası": "drop_penalty",
        "eligible_resources": "eligible_resources",
        "allowed_resources": "eligible_resources",
        "uygun_kaynaklar": "eligible_resources",
    },
    "costs": {
        "task_id": "task_id",
        "task": "task_id",
        "gorev_id": "task_id",
        "görev_id": "task_id",
        "is_id": "task_id",
        "iş_id": "task_id",
        "resource_id": "resource_id",
        "resource": "resource_id",
        "worker_id": "resource_id",
        "employee_id": "resource_id",
        "kaynak_id": "resource_id",
        "calisan_id": "resource_id",
        "çalışan_id": "resource_id",
        "cost": "cost",
        "assignment_cost": "cost",
        "maliyet": "cost",
    },
    "metadata": {
        "schema_version": "schema_version",
        "version": "schema_version",
        "sema_surumu": "schema_version",
        "şema_sürümü": "schema_version",
        "problem_id": "problem_id",
        "instance_id": "problem_id",
        "problem_kimligi": "problem_id",
        "problem_kimliği": "problem_id",
        "drop_enabled": "drop_enabled",
        "allow_unassigned": "drop_enabled",
        "drop_aktif": "drop_enabled",
        "drop_option": "drop_option",
        "unassigned_option": "drop_option",
        "drop_secenegi": "drop_option",
        "drop_seçeneği": "drop_option",
    },
}

INTEGER_RE = re.compile(r"\A(?:0|[1-9][0-9]*)\Z", re.ASCII)
SIGNED_INT_RE = re.compile(r"\A-(?:0|[1-9][0-9]*)\Z", re.ASCII)
DECIMAL_RE = re.compile(r"\A(?:0|[1-9][0-9]*)(?:\.[0-9]{1,8})?\Z", re.ASCII)
SIGNED_DECIMAL_RE = re.compile(r"\A-(?:0|[1-9][0-9]*)(?:\.[0-9]{1,8})?\Z", re.ASCII)

MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

FORMULA_PREFIXES = ("=", "+", "-", "@")
BOOLEAN_TRUE_TOKENS = frozenset({"true", "1", "yes", "evet"})
BOOLEAN_FALSE_TOKENS = frozenset({"false", "0", "no", "hayır", "hayir"})


def safe_value_preview(value: Any) -> str | None:
    """Create a bounded, sanitized preview of an offending cell value without leaking large payloads."""
    if value is None:
        return None
    raw = str(value)
    cleaned_chars = [
        " " if (ord(ch) < 32 or 127 <= ord(ch) <= 159) else ch
        for ch in raw[: MAX_VALUE_PREVIEW_LENGTH + 16]
    ]
    cleaned = "".join(cleaned_chars).strip()
    if len(raw) > MAX_VALUE_PREVIEW_LENGTH or len(cleaned) > MAX_VALUE_PREVIEW_LENGTH:
        return cleaned[: MAX_VALUE_PREVIEW_LENGTH - 3] + "..."
    return cleaned


@dataclass(frozen=True)
class P2AIssue:
    """Structured, source-located diagnostic issue for P2-A ingestion."""

    code: str
    file: str
    sheet: str | None
    row: int | None
    column: str | None
    cell: str | None
    field: str | None
    value_preview: str | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "file": self.file,
            "sheet": self.sheet,
            "row": self.row,
            "column": self.column,
            "cell": self.cell,
            "field": self.field,
            "value_preview": self.value_preview,
            "message": self.message,
        }


class P2AIngestionError(ValueError):
    """Fail-closed exception carrying structured source-located P2-A issue details."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int = 422,
        file: str = "yükleme",
        sheet: str | None = None,
        row: int | None = None,
        column: str | None = None,
        cell: str | None = None,
        field: str | None = None,
        value: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        issue_obj = P2AIssue(
            code=code,
            file=file,
            sheet=sheet,
            row=row,
            column=column,
            cell=cell,
            field=field,
            value_preview=safe_value_preview(value),
            message=message,
        )
        self.issue_obj = issue_obj
        self.issue = issue_obj.to_dict()
        self.issues = [self.issue]


@dataclass(frozen=True)
class P2AIngestionResult:
    """Result of a validated QITBusinessIngestionV1 import."""

    valid: bool
    schema_version: str
    canonical_problem: ResourceAllocationProblem
    canonical_sha256: str
    canonical_digest: str
    hash_domain: str
    counts: dict[str, int]
    canonical_tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "schema_version": self.schema_version,
            "canonical_problem": self.canonical_problem.to_dict(),
            "canonical_sha256": self.canonical_sha256,
            "canonical_digest": self.canonical_digest,
            "hash_domain": self.hash_domain,
            "counts": dict(self.counts),
            "canonical_tables": dict(self.canonical_tables),
            "issues": list(self.issues),
        }


def canonical_payload_bytes(problem: ResourceAllocationProblem | Mapping[str, Any]) -> bytes:
    """Return canonical UTF-8 JSON bytes for a ResourceAllocationProblem or its canonical dict."""
    payload = problem.to_dict() if isinstance(problem, ResourceAllocationProblem) else dict(problem)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_hash_preimage(problem: ResourceAllocationProblem | Mapping[str, Any]) -> bytes:
    """Return the domain-separated byte sequence `b'QIT_BIZ_V1:' + canonical_payload_bytes(problem)`."""
    return HASH_DOMAIN_BYTES + canonical_payload_bytes(problem)


def canonical_sha256_hex(problem: ResourceAllocationProblem | Mapping[str, Any]) -> str:
    """Return the 64-character lowercase hex SHA-256 of `canonical_hash_preimage(problem)`."""
    return hashlib.sha256(canonical_hash_preimage(problem)).hexdigest()


def canonical_digest(problem: ResourceAllocationProblem | Mapping[str, Any]) -> str:
    """Return the full prefixed digest `QIT_BIZ_V1:<64-hex>`."""
    return f"{HASH_DOMAIN_PREFIX}{canonical_sha256_hex(problem)}"


def normalize_nfkc_text(value: str) -> str:
    """Apply Unicode NFKC normalization and collapse internal/outer whitespace."""
    return " ".join(unicodedata.normalize("NFKC", value).split())


def collision_key(value: str) -> str:
    """Return the casefold collision key of a normalized string."""
    return normalize_nfkc_text(value).casefold()


def _safe_filename(filename: str) -> str:
    name = Path(filename).name[:100]
    return name or "dosya"


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in value)


def _has_formula_prefix(value: str) -> bool:
    if not value:
        return False
    if value[0] in ("\t", "\r", "\n"):
        return True
    stripped = value.lstrip()
    return bool(stripped) and stripped.startswith(FORMULA_PREFIXES)


def _err(
    code: str,
    message: str,
    where: Mapping[str, Any],
    *,
    status: int = 422,
    value: Any = None,
) -> None:
    raise P2AIngestionError(
        code,
        message,
        status=status,
        file=str(where.get("file") or "yükleme"),
        sheet=where.get("sheet"),
        row=where.get("row"),
        column=where.get("column"),
        cell=where.get("cell"),
        field=where.get("field"),
        value=value,
    )


class IngestionBudget:
    """Tracks cell count, cell character length, and cumulative UTF-8 text bytes."""

    def __init__(self) -> None:
        self.cells = 0
        self.text_bytes = 0

    def check_cell(self, value: Any, where: Mapping[str, Any]) -> None:
        self.cells += 1
        if self.cells > MAX_CELLS:
            _err("IMPORT_CELL_LIMIT", "Toplam hücre sınırı aşıldı.", where, status=413, value=value)
        if value is not None:
            text = str(value)
            if len(text) > MAX_CELL_LENGTH:
                _err(
                    "IMPORT_TEXT_LIMIT",
                    f"Hücre uzunluğu {MAX_CELL_LENGTH} karakter sınırını aşıyor.",
                    where,
                    status=413,
                    value=text,
                )
            encoded_len = len(text.encode("utf-8"))
            self.text_bytes += encoded_len
            if self.text_bytes > MAX_TOTAL_TEXT_BYTES:
                _err("IMPORT_TEXT_LIMIT", "Toplam metin boyutu sınırı aşıldı.", where, status=413, value=text)


@dataclass
class _CellEntry:
    value: Any
    raw_type: str  # "s", "n", "b", "inlineStr", "json", "empty"
    raw_token: str | None
    row: int
    col_index: int
    column: str
    cell: str


def _check_file_size(data: bytes, filename: str, sheet: str | None = None) -> None:
    if len(data) > MAX_FILE_BYTES:
        _err(
            "IMPORT_FILE_LIMIT",
            f"Dosya boyutu {MAX_FILE_BYTES} bayt (5 MB) sınırını aşıyor.",
            {"file": filename, "sheet": sheet},
            status=413,
        )


def _normalize_header_key(raw_header: Any, where: Mapping[str, Any]) -> str:
    if not isinstance(raw_header, str) or isinstance(raw_header, bool):
        _err("INVALID_HEADER", "Sütun başlığı metin olmalıdır.", where, value=raw_header)
    if len(raw_header) > MAX_CELL_LENGTH:
        _err("IMPORT_TEXT_LIMIT", "Başlık uzunluğu 500 karakter sınırını aşıyor.", where, status=413, value=raw_header)
    if _has_formula_prefix(raw_header):
        _err("FORMULA_INJECTION_RISK", "Başlık formül öneki içeremez.", where, value=raw_header)
    if _has_control_chars(raw_header):
        _err("INVALID_HEADER", "Başlık kontrol karakteri içeremez.", where, value=raw_header)
    nfkc = unicodedata.normalize("NFKC", raw_header).strip()
    if not nfkc:
        _err("INVALID_HEADER", "Sütun başlığı boş olamaz.", where, value=raw_header)
    return "_".join(nfkc.casefold().replace("-", " ").split())


def _map_table_headers(
    kind: str,
    header_cells: list[_CellEntry],
    *,
    file: str,
    sheet: str | None,
) -> list[tuple[str, str]]:
    """Map raw header cells to `(canonical_field, raw_header_label)` and validate completeness."""
    if not header_cells:
        _err(
            "INVALID_HEADER",
            f"{kind} tablosunda başlık satırı eksik veya boş.",
            {"file": file, "sheet": sheet, "row": 1, "cell": "A1"},
        )
    synonyms = HEADER_SYNONYMS[kind]
    mapped: list[tuple[str, str]] = []
    seen_canonical: dict[str, str] = {}

    for entry in header_cells:
        where = {
            "file": file,
            "sheet": sheet,
            "row": entry.row,
            "column": str(entry.value) if entry.value is not None else get_column_letter(entry.col_index),
            "cell": entry.cell,
        }
        norm_key = _normalize_header_key(entry.value, where)
        if norm_key not in synonyms:
            _err(
                "UNKNOWN_HEADER",
                f"{kind} tablosunda bilinmeyen veya belirsiz başlık: {safe_value_preview(entry.value)!r}.",
                where,
                value=entry.value,
            )
        canonical_field = synonyms[norm_key]
        raw_label = normalize_nfkc_text(str(entry.value))
        if canonical_field in seen_canonical:
            _err(
                "DUPLICATE_HEADER",
                f"{kind} tablosunda '{canonical_field}' alanı için yinelenen/çakışan başlık.",
                {**where, "field": canonical_field},
                value=entry.value,
            )
        seen_canonical[canonical_field] = raw_label
        mapped.append((canonical_field, raw_label))

    for req in REQUIRED_HEADERS[kind]:
        if req not in seen_canonical:
            _err(
                "MISSING_REQUIRED_HEADER",
                f"{kind} tablosunda zorunlu '{req}' başlığı eksik.",
                {"file": file, "sheet": sheet, "row": 1, "column": req, "cell": "A1", "field": req},
            )

    return mapped


def _read_csv_table(
    data: bytes,
    kind: str,
    filename: str,
    budget: IngestionBudget,
) -> list[list[_CellEntry]]:
    _check_file_size(data, filename, sheet=kind)
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        _err("INVALID_CSV_FORMAT", "CSV dosyası geçerli UTF-8 kodlamasında olmalıdır.", {"file": filename, "sheet": kind})
        raise AssertionError from exc

    class _BoundedLineStream:
        def __init__(self, text: str) -> None:
            self.stream = io.StringIO(text, newline="")
            self.record_bytes = 0
            self.current_row = 1

        def __iter__(self) -> "_BoundedLineStream":
            return self

        def __next__(self) -> str:
            line = self.stream.readline()
            if not line:
                raise StopIteration
            self.record_bytes += len(line.encode("utf-8"))
            if self.record_bytes > CSV_RECORD_LIMIT:
                _err(
                    "IMPORT_TEXT_LIMIT",
                    "CSV satır/kayıt bayt sınırı aşıldı.",
                    {"file": filename, "sheet": kind, "row": self.current_row},
                    status=413,
                )
            return line

    line_stream = _BoundedLineStream(decoded)
    reader = csv.reader(line_stream, strict=True)
    rows: list[list[_CellEntry]] = []
    max_rows = ROW_LIMITS[kind]
    try:
        for values in reader:
            record_num = len(rows) + 1
            row_idx = reader.line_num
            line_stream.record_bytes = 0
            line_stream.current_row = row_idx + 1
            if record_num > max_rows + 1:
                _err(
                    "INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                    "Metadata en fazla 1 veri satırı içerebilir."
                    if kind == "metadata"
                    else f"{kind} tablosu en fazla {max_rows} veri satırı içerebilir.",
                    {"file": filename, "sheet": kind, "row": row_idx, "cell": f"A{row_idx}"},
                    status=422 if kind == "metadata" else 413,
                )
            row_entries: list[_CellEntry] = []
            for col_idx, val in enumerate(values, 1):
                col_letter = get_column_letter(col_idx)
                coord = f"{col_letter}{row_idx}"
                where = {"file": filename, "sheet": kind, "row": row_idx, "column": col_letter, "cell": coord}
                budget.check_cell(val, where)
                row_entries.append(
                    _CellEntry(
                        value=val,
                        raw_type="s" if val != "" else "empty",
                        raw_token=val,
                        row=row_idx,
                        col_index=col_idx,
                        column=col_letter,
                        cell=coord,
                    )
                )
            rows.append(row_entries)
    except csv.Error as exc:
        _err(
            "INVALID_CSV_FORMAT",
            "CSV biçimi bozuk veya tırnaklama kurallarına uymuyor.",
            {"file": filename, "sheet": kind, "row": reader.line_num or (len(rows) + 1)},
        )
        raise AssertionError from exc

    return rows


def _check_xml_safety(xml_bytes: bytes, filename: str, member_path: str) -> None:
    head = xml_bytes[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        _err(
            "INVALID_XLSX_ARCHIVE",
            f"XLSX XML içinde yasaklı DOCTYPE/ENTITY bildirimi saptandı ({member_path}).",
            {"file": filename},
        )


def _check_rels_safety(xml_bytes: bytes, filename: str, rels_path: str) -> ET.Element:
    _check_xml_safety(xml_bytes, filename, rels_path)
    root = ET.fromstring(xml_bytes)
    for rel in root.findall(PKG_NS + "Relationship"):
        target_mode = rel.attrib.get("TargetMode", "")
        target = rel.attrib.get("Target", "")
        rel_type = rel.attrib.get("Type", "")
        if (
            target_mode.casefold() == "external"
            or "externallink" in rel_type.casefold()
            or "hyperlink" in rel_type.casefold()
            or target.casefold().startswith(("http://", "https://", "file://", "ftp://", "mailto:"))
        ):
            _err(
                "EXTERNAL_LINK_FORBIDDEN",
                "XLSX içinde harici bağlantı veya dış referans kabul edilmez.",
                {"file": filename},
                value=target,
            )
    return root


def _read_xlsx_tables(
    data: bytes,
    filename: str,
    budget: IngestionBudget,
) -> dict[str, list[list[_CellEntry]]]:
    _check_file_size(data, filename)
    try:
        archive = ZipFile(io.BytesIO(data))
        with archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ZIP_MEMBERS:
                _err("IMPORT_ZIP_LIMIT", "ZIP üye sayısı güvenli sınırı aşıyor.", {"file": filename}, status=413)
            seen_members: set[str] = set()
            declared_total = 0
            members: dict[str, Any] = {}
            for info in infos:
                path = info.filename
                normalized = path.casefold()
                if (
                    not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in ("", ".", "..") for part in path.rstrip("/").split("/"))
                    or normalized in seen_members
                    or (info.flag_bits & 1) != 0
                    or stat.S_ISLNK(info.external_attr >> 16)
                ):
                    _err(
                        "INVALID_XLSX_ARCHIVE",
                        "Güvensiz, şifreli, sembolik bağlantılı veya yinelenen ZIP girdisi.",
                        {"file": filename},
                        value=path,
                    )
                seen_members.add(normalized)
                if info.compress_size == 0 and info.file_size > 0 and info.compress_type != 0:
                    _err("IMPORT_ZIP_LIMIT", "Geçersiz ZIP sıkıştırma boyutu.", {"file": filename}, status=413)
                if (
                    info.file_size > MAX_ZIP_MEMBER_BYTES
                    or info.file_size > max(info.compress_size, 1) * MAX_ZIP_RATIO
                ):
                    _err(
                        "IMPORT_ZIP_LIMIT",
                        "ZIP üye boyutu veya sıkıştırma oranı sınırı (200x) aşıldı.",
                        {"file": filename},
                        status=413,
                    )
                declared_total += info.file_size
                if declared_total > MAX_UNCOMPRESSED_XLSX_BYTES:
                    _err(
                        "IMPORT_ZIP_LIMIT",
                        f"Açılmış XLSX toplam boyutu {MAX_UNCOMPRESSED_XLSX_BYTES} bayt (15 MB) sınırını aşıyor.",
                        {"file": filename},
                        status=413,
                    )
                members[path] = info

            raw_members: dict[str, bytes] = {}
            actual_total = 0
            for path, info in members.items():
                chunks: list[bytes] = []
                member_size = 0
                with archive.open(info) as stream:
                    while chunk := stream.read(65536):
                        member_size += len(chunk)
                        actual_total += len(chunk)
                        if member_size > MAX_ZIP_MEMBER_BYTES or actual_total > MAX_UNCOMPRESSED_XLSX_BYTES:
                            _err(
                                "IMPORT_ZIP_LIMIT",
                                "Gerçek ZIP açılım boyutu 15 MB sınırını aşıyor.",
                                {"file": filename},
                                status=413,
                            )
                        chunks.append(chunk)
                if member_size != info.file_size:
                    _err("INVALID_XLSX_ARCHIVE", "ZIP üye boyutu başlık bilgisiyle tutarsız.", {"file": filename})
                raw_bytes = b"".join(chunks)
                if path.endswith(".rels"):
                    _check_rels_safety(raw_bytes, filename, path)
                elif path.endswith(".xml"):
                    _check_xml_safety(raw_bytes, filename, path)
                if path.startswith("xl/externalLinks"):
                    _err(
                        "EXTERNAL_LINK_FORBIDDEN",
                        "XLSX harici bağlantı bileşeni içeremez.",
                        {"file": filename},
                        value=path,
                    )
                raw_members[path] = raw_bytes

            if "xl/workbook.xml" not in raw_members or "xl/_rels/workbook.xml.rels" not in raw_members:
                _err("INVALID_XLSX_ARCHIVE", "Eksik XLSX workbook yapısı.", {"file": filename})

            workbook_xml = ET.fromstring(raw_members["xl/workbook.xml"])
            if workbook_xml.find(MAIN_NS + "externalReferences") is not None:
                _err(
                    "EXTERNAL_LINK_FORBIDDEN",
                    "XLSX workbook harici referans içeremez.",
                    {"file": filename},
                )
            rels_xml = ET.fromstring(raw_members["xl/_rels/workbook.xml.rels"])
            rel_paths = {
                r.attrib["Id"]: r.attrib["Target"]
                for r in rels_xml.findall(PKG_NS + "Relationship")
                if "Id" in r.attrib and "Target" in r.attrib
            }
            sheets_node = workbook_xml.find(MAIN_NS + "sheets")
            if sheets_node is None:
                _err("INVALID_XLSX_ARCHIVE", "XLSX içinde sayfa tanımı bulunamadı.", {"file": filename})

            sheet_paths: dict[str, str] = {}
            actual_sheet_names: dict[str, str] = {}
            for s in sheets_node:
                raw_name = s.attrib.get("name", "")
                norm_name = normalize_nfkc_text(raw_name).casefold()
                if norm_name not in ALL_TABLES:
                    _err(
                        "INVALID_IMPORT_SCHEMA",
                        f"Beklenmeyen Excel sayfası: {safe_value_preview(raw_name)!r}.",
                        {"file": filename, "sheet": raw_name},
                        value=raw_name,
                    )
                if norm_name in sheet_paths:
                    _err(
                        "INVALID_IMPORT_SCHEMA",
                        f"Yinelenen Excel sayfası: {safe_value_preview(raw_name)!r}.",
                        {"file": filename, "sheet": raw_name},
                        value=raw_name,
                    )
                rel_id = s.attrib.get(REL_NS + "id", "")
                if rel_id not in rel_paths:
                    _err("INVALID_XLSX_ARCHIVE", "Excel sayfa ilişkisi çözümlenemedi.", {"file": filename, "sheet": raw_name})
                target = rel_paths[rel_id]
                resolved = (
                    str(PurePosixPath("xl") / target.lstrip("/"))
                    if not target.startswith("/xl/")
                    else target.lstrip("/")
                )
                if resolved not in raw_members:
                    _err("INVALID_XLSX_ARCHIVE", "Excel sayfa XML dosyası bulunamadı.", {"file": filename, "sheet": raw_name})
                sheet_paths[norm_name] = resolved
                actual_sheet_names[norm_name] = raw_name

            for req_sheet in MANDATORY_TABLES:
                if req_sheet not in sheet_paths:
                    _err(
                        "INVALID_IMPORT_SCHEMA",
                        f"XLSX içinde zorunlu '{req_sheet}' sayfası eksik.",
                        {"file": filename, "sheet": req_sheet},
                    )

            raw_types: dict[str, dict[str, tuple[str, str | None]]] = {}
            max_col_seen: dict[str, int] = {}
            for kind, xml_path in sheet_paths.items():
                root = ET.fromstring(raw_members[xml_path])
                if root.find(MAIN_NS + "hyperlinks") is not None:
                    _err(
                        "EXTERNAL_LINK_FORBIDDEN",
                        f"{kind} sayfasında köprü (hyperlink) kabul edilmez.",
                        {"file": filename, "sheet": kind},
                    )
                max_allowed_cols = len(CANONICAL_HEADERS[kind])
                max_allowed_rows = ROW_LIMITS[kind] + 1

                dim_node = root.find(MAIN_NS + "dimension")
                if dim_node is not None and "ref" in dim_node.attrib:
                    ref = dim_node.attrib["ref"]
                    parts = ref.split(":")
                    for part in parts:
                        try:
                            c_letters, r_num = coordinate_from_string(part)
                            if r_num > max_allowed_rows:
                                _err(
                                    "IMPORT_ROW_LIMIT",
                                    f"{kind} sayfası satır sınırı ({ROW_LIMITS[kind]}) aşıldı.",
                                    {"file": filename, "sheet": kind, "row": r_num, "cell": part},
                                    status=413,
                                )
                            if column_index_from_string(c_letters) > max_allowed_cols:
                                _err(
                                    "UNKNOWN_HEADER" if r_num == 1 else "IMPORT_CELL_LIMIT",
                                    f"{kind} sayfası sütun sınırı ({max_allowed_cols}) aşıldı.",
                                    {"file": filename, "sheet": kind, "row": r_num, "column": c_letters, "cell": part},
                                    status=422 if r_num == 1 else 413,
                                )
                        except ValueError:
                            pass

                cell_map: dict[str, tuple[str, str | None]] = {}
                raw_rows = 0
                sheet_max_col = 0
                for row_node in root.iter(MAIN_NS + "row"):
                    raw_rows += 1
                    row_number = int(row_node.attrib.get("r", raw_rows))
                    if raw_rows > max_allowed_rows or row_number > max_allowed_rows:
                        _err(
                            "INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                            f"{kind} sayfası satır sınırı ({ROW_LIMITS[kind]}) aşıldı.",
                            {"file": filename, "sheet": kind, "row": row_number, "cell": f"A{row_number}"},
                            status=422 if kind == "metadata" else 413,
                        )
                for cell_node in root.iter(MAIN_NS + "c"):
                    coord = cell_node.attrib.get("r", "")
                    if not coord:
                        _err("INVALID_XLSX_ARCHIVE", "Koordinatsız XML hücresi.", {"file": filename, "sheet": kind})
                    col_letters, row_number = coordinate_from_string(coord)
                    col_idx = column_index_from_string(col_letters)
                    sheet_max_col = max(sheet_max_col, col_idx)
                    where_cell = {
                        "file": filename,
                        "sheet": kind,
                        "row": row_number,
                        "column": col_letters,
                        "cell": coord,
                    }
                    if row_number > max_allowed_rows:
                        _err(
                            "INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                            f"{kind} sayfası satır sınırı ({ROW_LIMITS[kind]}) aşıldı.",
                            where_cell,
                            status=422 if kind == "metadata" else 413,
                        )
                    if coord in cell_map:
                        _err("INVALID_XLSX_ARCHIVE", "Yinelenen XML hücresi.", where_cell)
                    if cell_node.find(MAIN_NS + "f") is not None:
                        f_node = cell_node.find(MAIN_NS + "f")
                        f_text = f_node.text if f_node is not None else "="
                        _err(
                            "FORMULA_FORBIDDEN",
                            "Excel formül hücresi kabul edilmez.",
                            where_cell,
                            value=f_text,
                        )
                    c_type = cell_node.attrib.get("t", "n")
                    if c_type == "e":
                        _err("EXCEL_ERROR_CELL", "Excel hata hücresi (#REF!, #DIV/0! vb.) kabul edilmez.", where_cell)
                    if col_idx > max_allowed_cols and row_number > 1:
                        _err(
                            "IMPORT_CELL_LIMIT",
                            f"{kind} sayfası sütun sınırı ({max_allowed_cols}) aşıldı.",
                            where_cell,
                            status=413,
                        )
                    v_node = cell_node.find(MAIN_NS + "v")
                    cell_map[coord] = (c_type, v_node.text if v_node is not None else None)
                raw_types[kind] = cell_map
                max_col_seen[kind] = sheet_max_col

            book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
            try:
                result: dict[str, list[list[_CellEntry]]] = {}
                for kind in sheet_paths:
                    sheet_obj = book[actual_sheet_names[kind]]
                    cols_to_read = max(max_col_seen[kind], sheet_obj.max_column or 0)
                    rows: list[list[_CellEntry]] = []
                    for row_index, cells in enumerate(sheet_obj.iter_rows(max_col=cols_to_read), 1):
                        if row_index > ROW_LIMITS[kind] + 1:
                            _err(
                                "INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                                f"{kind} sayfası satır sınırı aşıldı.",
                                {"file": filename, "sheet": kind, "row": row_index, "cell": f"A{row_index}"},
                                status=422 if kind == "metadata" else 413,
                            )
                        row_entries: list[_CellEntry] = []
                        for col_index, cell in enumerate(cells, 1):
                            col_letter = get_column_letter(col_index)
                            coord = f"{col_letter}{row_index}"
                            where = {
                                "file": filename,
                                "sheet": kind,
                                "row": row_index,
                                "column": col_letter,
                                "cell": coord,
                            }
                            typ, token = raw_types[kind].get(coord, ("empty", None))
                            if getattr(cell, "data_type", None) == "f":
                                _err("FORMULA_FORBIDDEN", "Excel formül hücresi kabul edilmez.", where, value=cell.value)
                            if typ not in ("n", "s", "inlineStr", "b", "str", "empty"):
                                _err("INVALID_IMPORT_CELL", "Desteklenmeyen Excel hücre türü.", where, value=cell.value)
                            val = cell.value
                            budget.check_cell(val, where)
                            row_entries.append(
                                _CellEntry(
                                    value=val,
                                    raw_type="empty" if val is None else typ,
                                    raw_token=token,
                                    row=row_index,
                                    col_index=col_index,
                                    column=col_letter,
                                    cell=coord,
                                )
                            )
                        rows.append(row_entries)
                    result[kind] = rows
                return result
            finally:
                book.close()
    except P2AIngestionError:
        raise
    except (BadZipFile, KeyError, ValueError, ET.ParseError, OSError, TypeError) as exc:
        raise P2AIngestionError(
            "INVALID_XLSX_ARCHIVE",
            "Geçerli ve güvenli bir .xlsx dosyası bekleniyor.",
            status=422,
            file=filename,
        ) from exc


def _parse_identifier(entry: _CellEntry, where: Mapping[str, Any], *, allow_empty: bool = False) -> str | None:
    val = entry.value
    if val is None or (isinstance(val, str) and val == ""):
        if allow_empty:
            return None
        _err("MISSING_REQUIRED_VALUE", f"Zorunlu '{where.get('field')}' alanı boş olamaz.", where, value=val)
    if isinstance(val, bool) or entry.raw_type == "b" or not isinstance(val, str):
        _err("INVALID_TYPE", f"'{where.get('field')}' alanı metin olmalıdır.", where, value=val)
    if _has_formula_prefix(val):
        _err(
            "FORMULA_INJECTION_RISK",
            f"'{where.get('field')}' alanı formül enjeksiyonu riski taşıyan önek içeremez.",
            where,
            value=val,
        )
    if _has_control_chars(val):
        _err("INVALID_CHARACTER", f"'{where.get('field')}' alanı kontrol karakteri içeremez.", where, value=val)
    if "," in val or "|" in val:
        _err(
            "INVALID_IDENTIFIER",
            f"'{where.get('field')}' kimliği ayırıcı karakter (',' veya '|') içeremez.",
            where,
            value=val,
        )
    normalized = normalize_nfkc_text(val)
    if not normalized:
        if allow_empty:
            return None
        _err("MISSING_REQUIRED_VALUE", f"'{where.get('field')}' alanı yalnızca boşluktan oluşamaz.", where, value=val)
    if _has_formula_prefix(normalized):
        _err(
            "FORMULA_INJECTION_RISK",
            f"'{where.get('field')}' alanı formül enjeksiyonu riski taşıyan önek içeremez.",
            where,
            value=val,
        )
    return normalized


def _parse_non_negative_int(
    entry: _CellEntry,
    where: Mapping[str, Any],
    *,
    required: bool,
) -> int | None:
    val = entry.value
    if val is None or (isinstance(val, str) and val == ""):
        if required:
            _err("MISSING_REQUIRED_VALUE", f"Zorunlu '{where.get('field')}' alanı boş olamaz.", where, value=val)
        return None
    if isinstance(val, bool) or entry.raw_type == "b":
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' alanı mantıksal (bool) değer olamaz.", where, value=val)

    if isinstance(val, str):
        if _has_control_chars(val):
            _err("INVALID_NUMBER_FORMAT", "Sayısal alanda kontrol karakteri kabul edilmez.", where, value=val)
        stripped = val.lstrip()
        if stripped.startswith(("=", "+", "@")) or val.startswith(("\t", "\r", "\n")):
            if stripped.startswith("+") and stripped[1:].isdigit():
                _err("INVALID_NUMBER_FORMAT", "Sayısal alanda '+' işareti kabul edilmez.", where, value=val)
            _err("FORMULA_INJECTION_RISK", "Hücre formül enjeksiyonu riski taşıyor.", where, value=val)
        token = val.strip()
        if not token:
            _err("INVALID_NUMBER_FORMAT", "Sayısal alan yalnızca boşluk olamaz.", where, value=val)
        if SIGNED_INT_RE.fullmatch(token):
            _err(
                "INVALID_WORKLOAD_RANGE" if "workload" in str(where.get("field")) else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=val,
            )
        if not INTEGER_RE.fullmatch(token) or len(token) > 16:
            _err(
                "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı kanonik negatif olmayan tamsayı olmalıdır.",
                where,
                value=val,
            )
        parsed = int(token)
        if parsed > MAX_SAFE_INT:
            _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' güvenli tamsayı sınırını aşıyor.", where, value=val)
        return parsed

    if entry.raw_type == "n" and entry.raw_token is not None:
        raw_tok = entry.raw_token.strip()
        if "e" in raw_tok.lower():
            _err("INVALID_NUMBER_FORMAT", "Bilimsel gösterim kabul edilmez.", where, value=raw_tok)
        digits_only = raw_tok.lstrip("-").replace(".", "")
        if len(digits_only) > MAX_XLSX_NUMERIC_DIGITS:
            _err(
                "XLSX_NUMERIC_PRECISION",
                "15 basamaktan büyük sayısal Excel hücresi kabul edilmez; metin hücresi kullanın.",
                where,
                value=raw_tok,
            )
        if SIGNED_INT_RE.fullmatch(raw_tok):
            _err(
                "INVALID_WORKLOAD_RANGE" if "workload" in str(where.get("field")) else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=raw_tok,
            )
        if not INTEGER_RE.fullmatch(raw_tok):
            _err(
                "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı tam sayı olmalıdır; kesirli değer kabul edilmez.",
                where,
                value=raw_tok,
            )
        parsed = int(raw_tok)
        if not isinstance(val, int) or val != parsed:
            _err("XLSX_NUMERIC_PRECISION", "Excel sayısal hücre değeri XML token ile uyuşmuyor.", where, value=val)
        return parsed

    if type(val) is int:
        if val < 0:
            _err(
                "INVALID_WORKLOAD_RANGE" if "workload" in str(where.get("field")) else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=val,
            )
        if val > MAX_SAFE_INT:
            _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' güvenli tamsayı sınırını aşıyor.", where, value=val)
        return val

    _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' alanı negatif olmayan tamsayı olmalıdır.", where, value=val)
    raise AssertionError


def _parse_finite_decimal(
    entry: _CellEntry,
    where: Mapping[str, Any],
    *,
    required: bool,
) -> float | None:
    val = entry.value
    if val is None or (isinstance(val, str) and val == ""):
        if required:
            _err("MISSING_REQUIRED_VALUE", f"Zorunlu '{where.get('field')}' alanı boş olamaz.", where, value=val)
        return None
    if isinstance(val, bool) or entry.raw_type == "b":
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' alanı mantıksal (bool) değer olamaz.", where, value=val)

    token: str
    if isinstance(val, str):
        if _has_control_chars(val):
            _err("INVALID_NUMBER_FORMAT", "Sayısal alanda kontrol karakteri kabul edilmez.", where, value=val)
        stripped = val.lstrip()
        if stripped.startswith(("=", "+", "@")) or val.startswith(("\t", "\r", "\n")):
            if stripped.startswith("+") and (stripped[1:].replace(".", "", 1).isdigit()):
                _err("INVALID_NUMBER_FORMAT", "Sayısal alanda '+' işareti kabul edilmez.", where, value=val)
            _err("FORMULA_INJECTION_RISK", "Hücre formül enjeksiyonu riski taşıyor.", where, value=val)
        token = val.strip()
        if not token:
            _err("INVALID_NUMBER_FORMAT", "Sayısal alan yalnızca boşluk olamaz.", where, value=val)
        if "," in token:
            _err(
                "INVALID_NUMBER_FORMAT",
                "Belirsiz yerel ondalık virgül kabul edilmez; nokta ('.') kullanın.",
                where,
                value=val,
            )
        if SIGNED_DECIMAL_RE.fullmatch(token):
            _err(
                "DROP_POLICY_VIOLATION" if where.get("field") == "drop_penalty" else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=val,
            )
        if not DECIMAL_RE.fullmatch(token):
            _err(
                "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı en fazla {MAX_DECIMAL_PLACES} ondalıklı sonlu sayı olmalıdır.",
                where,
                value=val,
            )
    elif entry.raw_type == "n" and entry.raw_token is not None:
        token = entry.raw_token.strip()
        if "e" in token.lower():
            _err("INVALID_NUMBER_FORMAT", "Bilimsel gösterim kabul edilmez.", where, value=token)
        digits_only = token.lstrip("-").replace(".", "")
        if len(digits_only) > MAX_XLSX_NUMERIC_DIGITS:
            _err(
                "XLSX_NUMERIC_PRECISION",
                "15 basamaktan büyük sayısal Excel hücresi kabul edilmez; metin hücresi kullanın.",
                where,
                value=token,
            )
        if SIGNED_DECIMAL_RE.fullmatch(token):
            _err(
                "DROP_POLICY_VIOLATION" if where.get("field") == "drop_penalty" else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=token,
            )
        if not DECIMAL_RE.fullmatch(token):
            _err(
                "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı en fazla {MAX_DECIMAL_PLACES} ondalıklı sonlu sayı olmalıdır.",
                where,
                value=token,
            )
    elif isinstance(val, (int, float)):
        if not math.isfinite(val):
            _err("INVALID_NUMBER_FORMAT", "NaN veya sonsuz sayı kabul edilmez.", where, value=val)
        token = str(val)
        if "e" in token.lower():
            _err("INVALID_NUMBER_FORMAT", "Bilimsel gösterim kabul edilmez.", where, value=val)
        if SIGNED_DECIMAL_RE.fullmatch(token):
            _err(
                "DROP_POLICY_VIOLATION" if where.get("field") == "drop_penalty" else "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı negatif olamaz.",
                where,
                value=val,
            )
        if not DECIMAL_RE.fullmatch(token):
            _err(
                "INVALID_NUMBER_FORMAT",
                f"'{where.get('field')}' alanı en fazla {MAX_DECIMAL_PLACES} ondalıklı sonlu sayı olmalıdır.",
                where,
                value=val,
            )
    else:
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' alanı geçerli bir sayı olmalıdır.", where, value=val)
        raise AssertionError

    int_part = token.split(".", 1)[0]
    if len(int_part) > MAX_XLSX_NUMERIC_DIGITS:
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' sayı büyüklüğü güvenli sınırı aşıyor.", where, value=token)

    try:
        dec = Decimal(token)
        float_val = float(dec)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' geçerli bir ondalık sayı değil.", where, value=token)
        raise AssertionError from exc

    if not math.isfinite(float_val) or float_val < 0.0:
        _err("INVALID_NUMBER_FORMAT", f"'{where.get('field')}' sonlu ve negatif olmayan bir sayı olmalıdır.", where, value=token)
    if float_val == 0.0:
        float_val = 0.0

    try:
        compute_exact_integer_scaling([float_val], max_decimal_places=MAX_DECIMAL_PLACES)
    except SolverExecutionError as exc:
        _err(
            "INVALID_NUMBER_FORMAT",
            f"'{where.get('field')}' değeri kayıpsız 8 basamaklı tamsayı ölçeklemeye uygun değil.",
            where,
            value=token,
        )
        raise AssertionError from exc

    return float_val


def _parse_boolean(
    entry: _CellEntry,
    where: Mapping[str, Any],
    *,
    default: bool | None = None,
) -> bool | None:
    val = entry.value
    if val is None or (isinstance(val, str) and val == ""):
        return default
    if isinstance(val, bool):
        return val
    if entry.raw_type == "b" and entry.raw_token in ("0", "1"):
        return entry.raw_token == "1"
    if isinstance(val, str):
        if _has_control_chars(val):
            _err("INVALID_BOOLEAN_FORMAT", "Mantıksal alanda kontrol karakteri kabul edilmez.", where, value=val)
        if _has_formula_prefix(val):
            _err("FORMULA_INJECTION_RISK", "Mantıksal alanda formül öneki kabul edilmez.", where, value=val)
        norm = normalize_nfkc_text(val).casefold()
        if norm in BOOLEAN_TRUE_TOKENS:
            return True
        if norm in BOOLEAN_FALSE_TOKENS:
            return False
    _err(
        "INVALID_BOOLEAN_FORMAT",
        f"'{where.get('field')}' alanı yalnızca true/false (veya 1/0, evet/hayır) olabilir.",
        where,
        value=val,
    )
    raise AssertionError


def _parse_token_list(
    entry: _CellEntry,
    where: Mapping[str, Any],
    *,
    allow_empty: bool = True,
    max_items: int = MAX_SKILLS_PER_ROW,
) -> list[str] | None:
    val = entry.value
    if val is None or (isinstance(val, str) and val == ""):
        return [] if allow_empty else None
    if isinstance(val, bool) or entry.raw_type == "b":
        _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' alanı metin listesi olmalıdır.", where, value=val)

    raw_items: list[Any]
    if isinstance(val, (list, tuple)):
        if len(val) == 0 and not allow_empty:
            _err("EMPTY_ELIGIBLE_RESOURCES", f"'{where.get('field')}' listesi boş olamaz.", where, value=val)
        raw_items = list(val)
    elif isinstance(val, str):
        if _has_control_chars(val):
            _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' alanı kontrol karakteri içeremez.", where, value=val)
        if _has_formula_prefix(val):
            _err("FORMULA_INJECTION_RISK", f"'{where.get('field')}' alanı formül öneki içeremez.", where, value=val)
        if "|" in val or ";" in val:
            _err(
                "INVALID_LIST_FORMAT",
                f"'{where.get('field')}' alanında yalnızca virgül (',') ayırıcı olarak kullanılabilir.",
                where,
                value=val,
            )
        if not val.strip():
            _err(
                "EMPTY_ELIGIBLE_RESOURCES" if where.get("field") == "eligible_resources" else "INVALID_LIST_FORMAT",
                f"'{where.get('field')}' alanı yalnızca boşluktan oluşamaz.",
                where,
                value=val,
            )
        raw_items = val.split(",")
    else:
        _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' alanı virgülle ayrılmış metin olmalıdır.", where, value=val)
        raise AssertionError

    if len(raw_items) > max_items:
        _err(
            "IMPORT_TEXT_LIMIT",
            f"'{where.get('field')}' alanında en fazla {max_items} öğe bulunabilir.",
            where,
            status=413,
            value=val,
        )

    cleaned: list[str] = []
    seen_keys: set[str] = set()
    for item in raw_items:
        if isinstance(item, bool) or not isinstance(item, str):
            _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' öğeleri metin olmalıdır.", where, value=item)
        if _has_control_chars(item):
            _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' öğesi kontrol karakteri içeremez.", where, value=item)
        if _has_formula_prefix(item):
            _err("FORMULA_INJECTION_RISK", f"'{where.get('field')}' öğesi formül öneki içeremez.", where, value=item)
        if "," in item or "|" in item:
            _err("INVALID_LIST_FORMAT", f"'{where.get('field')}' öğesi ayırıcı karakter içeremez.", where, value=item)
        norm_item = normalize_nfkc_text(item)
        if not norm_item:
            _err(
                "EMPTY_ELIGIBLE_RESOURCES" if where.get("field") == "eligible_resources" else "INVALID_LIST_FORMAT",
                f"'{where.get('field')}' içinde boş öğe bulunamaz.",
                where,
                value=val,
            )
        if _has_formula_prefix(norm_item):
            _err("FORMULA_INJECTION_RISK", f"'{where.get('field')}' öğesi formül öneki içeremez.", where, value=item)
        key = norm_item.casefold()
        if key in seen_keys:
            _err(
                "ID_COLLISION",
                f"'{where.get('field')}' içinde yinelenen veya büyük/küçük harf çakışmalı öğe: {safe_value_preview(norm_item)!r}.",
                where,
                value=val,
            )
        seen_keys.add(key)
        cleaned.append(norm_item)

    return cleaned


def _build_canonical_from_tables(
    tables: Mapping[str, list[list[_CellEntry]]],
    *,
    files_map: Mapping[str, str],
    sheets_map: Mapping[str, str | None],
) -> P2AIngestionResult:
    for req_table in MANDATORY_TABLES:
        if req_table not in tables:
            _err(
                "INVALID_IMPORT_SCHEMA",
                f"Zorunlu '{req_table}' tablosu eksik.",
                {"file": files_map.get(req_table, "yükleme"), "sheet": sheets_map.get(req_table)},
            )

    mapped_headers: dict[str, list[tuple[str, str]]] = {}
    table_records: dict[str, list[dict[str, _CellEntry]]] = {}

    for kind in ALL_TABLES:
        if kind not in tables:
            continue
        rows = tables[kind]
        file_name = files_map[kind]
        sheet_name = sheets_map[kind]
        if not rows:
            _err(
                "INVALID_HEADER",
                f"{kind} tablosu boş olamaz.",
                {"file": file_name, "sheet": sheet_name, "row": 1, "cell": "A1"},
            )
        headers = _map_table_headers(kind, rows[0], file=file_name, sheet=sheet_name)
        mapped_headers[kind] = headers
        data_rows = rows[1:]
        if kind == "metadata":
            if len(data_rows) != 1:
                _err(
                    "INVALID_IMPORT_SCHEMA",
                    "Metadata tablosu tam olarak 1 veri satırı içermelidir.",
                    {"file": file_name, "sheet": sheet_name, "row": len(rows) + 1},
                )
        else:
            if not data_rows:
                _err(
                    "INVALID_IMPORT_SCHEMA",
                    f"{kind} tablosunda en az 1 veri satırı bulunmalıdır.",
                    {"file": file_name, "sheet": sheet_name, "row": 1},
                )
            if len(data_rows) > ROW_LIMITS[kind]:
                _err(
                    "IMPORT_ROW_LIMIT",
                    f"{kind} tablosu en fazla {ROW_LIMITS[kind]} veri satırı içerebilir.",
                    {"file": file_name, "sheet": sheet_name, "row": ROW_LIMITS[kind] + 2},
                    status=413,
                )

        records: list[dict[str, _CellEntry]] = []
        for row_entries in data_rows:
            row_num = row_entries[0].row if row_entries else 2
            if not row_entries or all(
                e.value is None or (isinstance(e.value, str) and not e.value.strip())
                for e in row_entries
            ):
                _err(
                    "INVALID_ROW_SHAPE",
                    f"{kind} tablosunda boş veri satırı kabul edilmez.",
                    {"file": file_name, "sheet": sheet_name, "row": row_num, "cell": f"A{row_num}"},
                )
            if len(row_entries) != len(headers):
                _err(
                    "INVALID_ROW_SHAPE",
                    f"{kind} tablosunda {len(headers)} sütun beklenirken {len(row_entries)} sütun bulundu.",
                    {"file": file_name, "sheet": sheet_name, "row": row_num, "cell": f"A{row_num}"},
                )
            rec: dict[str, _CellEntry] = {}
            for (canon_field, raw_label), entry in zip(headers, row_entries):
                rec[canon_field] = _CellEntry(
                    value=entry.value,
                    raw_type=entry.raw_type,
                    raw_token=entry.raw_token,
                    row=entry.row,
                    col_index=entry.col_index,
                    column=raw_label,
                    cell=entry.cell,
                )
            records.append(rec)
        table_records[kind] = records

    # 1. Parse optional metadata
    problem_id = DEFAULT_PROBLEM_ID
    drop_enabled = DEFAULT_DROP_ENABLED
    drop_option = DEFAULT_DROP_OPTION

    if "metadata" in table_records:
        meta_rec = table_records["metadata"][0]
        meta_file = files_map["metadata"]
        meta_sheet = sheets_map["metadata"]

        if "schema_version" in meta_rec:
            entry = meta_rec["schema_version"]
            where = {
                "file": meta_file,
                "sheet": meta_sheet,
                "row": entry.row,
                "column": entry.column,
                "cell": entry.cell,
                "field": "schema_version",
            }
            if entry.value is not None and str(entry.value) != "":
                if isinstance(entry.value, bool) or entry.raw_type == "b":
                    _err("INVALID_SCHEMA_VERSION", "schema_version mantıksal değer olamaz.", where, value=entry.value)
                sv_str = normalize_nfkc_text(str(entry.value))
                if _has_formula_prefix(sv_str):
                    _err("FORMULA_INJECTION_RISK", "schema_version formül öneki içeremez.", where, value=entry.value)
                if sv_str not in ACCEPTED_SCHEMA_VERSIONS:
                    _err(
                        "INVALID_SCHEMA_VERSION",
                        f"Desteklenmeyen schema_version: {safe_value_preview(sv_str)!r}.",
                        where,
                        value=entry.value,
                    )

        if "problem_id" in meta_rec:
            entry = meta_rec["problem_id"]
            where = {
                "file": meta_file,
                "sheet": meta_sheet,
                "row": entry.row,
                "column": entry.column,
                "cell": entry.cell,
                "field": "problem_id",
            }
            parsed_pid = _parse_identifier(entry, where, allow_empty=True)
            if parsed_pid is not None:
                if len(parsed_pid) > 120:
                    _err("INVALID_IDENTIFIER", "problem_id 120 karakteri aşamaz.", where, value=parsed_pid)
                problem_id = parsed_pid

        if "drop_enabled" in meta_rec:
            entry = meta_rec["drop_enabled"]
            where = {
                "file": meta_file,
                "sheet": meta_sheet,
                "row": entry.row,
                "column": entry.column,
                "cell": entry.cell,
                "field": "drop_enabled",
            }
            parsed_de = _parse_boolean(entry, where, default=DEFAULT_DROP_ENABLED)
            assert parsed_de is not None
            drop_enabled = parsed_de

        if "drop_option" in meta_rec:
            entry = meta_rec["drop_option"]
            where = {
                "file": meta_file,
                "sheet": meta_sheet,
                "row": entry.row,
                "column": entry.column,
                "cell": entry.cell,
                "field": "drop_option",
            }
            parsed_do = _parse_identifier(entry, where, allow_empty=True)
            if parsed_do is not None:
                drop_option = parsed_do

    drop_option_key = drop_option.casefold()

    # 2. Parse resources
    res_file = files_map["resources"]
    res_sheet = sheets_map["resources"]
    resource_ids: list[str] = []
    resource_by_key: dict[str, str] = {}
    capacities: dict[str, int] = {}
    available_skills_map: dict[str, list[str]] = {}
    has_any_resource_skills = False
    min_workload_map: dict[str, int] = {}
    max_workload_map: dict[str, int] = {}
    canonical_skill_by_key: dict[str, str] = {}

    for rec in table_records["resources"]:
        id_entry = rec["resource_id"]
        id_where = {
            "file": res_file,
            "sheet": res_sheet,
            "row": id_entry.row,
            "column": id_entry.column,
            "cell": id_entry.cell,
            "field": "resource_id",
        }
        rid = _parse_identifier(id_entry, id_where, allow_empty=False)
        assert rid is not None
        rkey = rid.casefold()
        if rkey == drop_option_key:
            _err(
                "ID_COLLISION",
                f"Kaynak kimliği '{rid}' drop_option ('{drop_option}') ile çakışıyor.",
                id_where,
                value=id_entry.value,
            )
        if rkey in resource_by_key:
            _err(
                "ID_COLLISION",
                f"Yinelenen veya büyük/küçük harf çakışmalı kaynak kimliği: '{rid}'.",
                id_where,
                value=id_entry.value,
            )
        resource_by_key[rkey] = rid
        resource_ids.append(rid)

        cap_entry = rec["capacity"]
        cap_where = {
            "file": res_file,
            "sheet": res_sheet,
            "row": cap_entry.row,
            "column": cap_entry.column,
            "cell": cap_entry.cell,
            "field": "capacity",
        }
        cap_val = _parse_non_negative_int(cap_entry, cap_where, required=True)
        assert cap_val is not None
        capacities[rid] = cap_val

        if "skills" in rec:
            sk_entry = rec["skills"]
            sk_where = {
                "file": res_file,
                "sheet": res_sheet,
                "row": sk_entry.row,
                "column": sk_entry.column,
                "cell": sk_entry.cell,
                "field": "skills",
            }
            skills_list = _parse_token_list(sk_entry, sk_where, allow_empty=True, max_items=MAX_SKILLS_PER_ROW) or []
            for sk in skills_list:
                skey = sk.casefold()
                if skey in canonical_skill_by_key and canonical_skill_by_key[skey] != sk:
                    _err(
                        "ID_COLLISION",
                        f"Beceri adında büyük/küçük harf çakışması: '{sk}' vs '{canonical_skill_by_key[skey]}'.",
                        sk_where,
                        value=sk,
                    )
                canonical_skill_by_key[skey] = sk
            if skills_list:
                has_any_resource_skills = True
            available_skills_map[rid] = skills_list
        else:
            available_skills_map[rid] = []

        min_w: int | None = None
        max_w: int | None = None
        if "min_workload" in rec:
            min_entry = rec["min_workload"]
            min_where = {
                "file": res_file,
                "sheet": res_sheet,
                "row": min_entry.row,
                "column": min_entry.column,
                "cell": min_entry.cell,
                "field": "min_workload",
            }
            min_w = _parse_non_negative_int(min_entry, min_where, required=False)
            if min_w is not None:
                min_workload_map[rid] = min_w

        if "max_workload" in rec:
            max_entry = rec["max_workload"]
            max_where = {
                "file": res_file,
                "sheet": res_sheet,
                "row": max_entry.row,
                "column": max_entry.column,
                "cell": max_entry.cell,
                "field": "max_workload",
            }
            max_w = _parse_non_negative_int(max_entry, max_where, required=False)
            if max_w is not None:
                max_workload_map[rid] = max_w

        if min_w is not None and max_w is not None and min_w > max_w:
            max_entry = rec["max_workload"]
            _err(
                "INVALID_WORKLOAD_RANGE",
                f"Kaynak '{rid}' için min_workload ({min_w}) > max_workload ({max_w}) olamaz.",
                {
                    "file": res_file,
                    "sheet": res_sheet,
                    "row": max_entry.row,
                    "column": max_entry.column,
                    "cell": max_entry.cell,
                    "field": "max_workload",
                },
                value=max_entry.value,
            )

    # 3. Parse tasks
    task_file = files_map["tasks"]
    task_sheet = sheets_map["tasks"]
    task_ids: list[str] = []
    task_by_key: dict[str, str] = {}
    task_workload_map: dict[str, int] = {}
    has_any_task_workload = False
    required_skills_map: dict[str, list[str]] = {}
    has_any_required_skills = False
    drop_penalties_map: dict[str, float] = {}
    task_allow_drop_map: dict[str, bool] = {}
    task_eligible_real_map: dict[str, list[str]] = {}
    task_explicit_eligible_map: dict[str, bool] = {}

    for rec in table_records["tasks"]:
        tid_entry = rec["task_id"]
        tid_where = {
            "file": task_file,
            "sheet": task_sheet,
            "row": tid_entry.row,
            "column": tid_entry.column,
            "cell": tid_entry.cell,
            "field": "task_id",
        }
        tid = _parse_identifier(tid_entry, tid_where, allow_empty=False)
        assert tid is not None
        tkey = tid.casefold()
        if tkey in task_by_key:
            _err(
                "ID_COLLISION",
                f"Yinelenen veya büyük/küçük harf çakışmalı görev kimliği: '{tid}'.",
                tid_where,
                value=tid_entry.value,
            )
        task_by_key[tkey] = tid
        task_ids.append(tid)

        if "workload" in rec:
            w_entry = rec["workload"]
            w_where = {
                "file": task_file,
                "sheet": task_sheet,
                "row": w_entry.row,
                "column": w_entry.column,
                "cell": w_entry.cell,
                "field": "workload",
            }
            w_val = _parse_non_negative_int(w_entry, w_where, required=False)
            if w_val is not None:
                has_any_task_workload = True
                task_workload_map[tid] = w_val
            else:
                task_workload_map[tid] = 1
        else:
            task_workload_map[tid] = 1

        if "required_skills" in rec:
            rsk_entry = rec["required_skills"]
            rsk_where = {
                "file": task_file,
                "sheet": task_sheet,
                "row": rsk_entry.row,
                "column": rsk_entry.column,
                "cell": rsk_entry.cell,
                "field": "required_skills",
            }
            req_list = _parse_token_list(rsk_entry, rsk_where, allow_empty=True, max_items=MAX_SKILLS_PER_ROW) or []
            for sk in req_list:
                skey = sk.casefold()
                if skey in canonical_skill_by_key and canonical_skill_by_key[skey] != sk:
                    _err(
                        "ID_COLLISION",
                        f"Gerekli beceri adında büyük/küçük harf çakışması: '{sk}' vs '{canonical_skill_by_key[skey]}'.",
                        rsk_where,
                        value=sk,
                    )
                canonical_skill_by_key[skey] = sk
            if req_list:
                has_any_required_skills = True
            required_skills_map[tid] = req_list
        else:
            required_skills_map[tid] = []

        explicit_allow_drop: bool | None = None
        if "allow_drop" in rec:
            ad_entry = rec["allow_drop"]
            ad_where = {
                "file": task_file,
                "sheet": task_sheet,
                "row": ad_entry.row,
                "column": ad_entry.column,
                "cell": ad_entry.cell,
                "field": "allow_drop",
            }
            explicit_allow_drop = _parse_boolean(ad_entry, ad_where, default=None)

        penalty_val: float | None = None
        if "drop_penalty" in rec:
            dp_entry = rec["drop_penalty"]
            dp_where = {
                "file": task_file,
                "sheet": task_sheet,
                "row": dp_entry.row,
                "column": dp_entry.column,
                "cell": dp_entry.cell,
                "field": "drop_penalty",
            }
            penalty_val = _parse_finite_decimal(dp_entry, dp_where, required=False)

        if not drop_enabled:
            if explicit_allow_drop is True:
                ad_entry = rec["allow_drop"]
                _err(
                    "DROP_POLICY_VIOLATION",
                    f"drop_enabled=false iken görev '{tid}' için allow_drop=true olamaz.",
                    {
                        "file": task_file,
                        "sheet": task_sheet,
                        "row": ad_entry.row,
                        "column": ad_entry.column,
                        "cell": ad_entry.cell,
                        "field": "allow_drop",
                    },
                    value=ad_entry.value,
                )
            if penalty_val is not None:
                dp_entry = rec["drop_penalty"]
                _err(
                    "DROP_POLICY_VIOLATION",
                    f"drop_enabled=false iken görev '{tid}' için drop_penalty tanımlanamaz.",
                    {
                        "file": task_file,
                        "sheet": task_sheet,
                        "row": dp_entry.row,
                        "column": dp_entry.column,
                        "cell": dp_entry.cell,
                        "field": "drop_penalty",
                    },
                    value=dp_entry.value,
                )
            task_allow_drop_map[tid] = False
        else:
            effective_allow_drop = explicit_allow_drop if explicit_allow_drop is not None else True
            if not effective_allow_drop:
                if penalty_val is not None:
                    dp_entry = rec["drop_penalty"]
                    _err(
                        "DROP_POLICY_VIOLATION",
                        f"allow_drop=false olan görev '{tid}' için drop_penalty tanımlanamaz.",
                        {
                            "file": task_file,
                            "sheet": task_sheet,
                            "row": dp_entry.row,
                            "column": dp_entry.column,
                            "cell": dp_entry.cell,
                            "field": "drop_penalty",
                        },
                        value=dp_entry.value,
                    )
                task_allow_drop_map[tid] = False
            else:
                if penalty_val is None:
                    err_entry = rec.get("drop_penalty", tid_entry)
                    _err(
                        "DROP_POLICY_VIOLATION",
                        f"allow_drop etkin olan görev '{tid}' için drop_penalty zorunludur.",
                        {
                            "file": task_file,
                            "sheet": task_sheet,
                            "row": err_entry.row,
                            "column": err_entry.column if "drop_penalty" in rec else "drop_penalty",
                            "cell": err_entry.cell,
                            "field": "drop_penalty",
                        },
                    )
                assert penalty_val is not None
                task_allow_drop_map[tid] = True
                drop_penalties_map[tid] = penalty_val

        if "eligible_resources" in rec:
            el_entry = rec["eligible_resources"]
            el_where = {
                "file": task_file,
                "sheet": task_sheet,
                "row": el_entry.row,
                "column": el_entry.column,
                "cell": el_entry.cell,
                "field": "eligible_resources",
            }
            if el_entry.value is None or (isinstance(el_entry.value, str) and el_entry.value == ""):
                task_eligible_real_map[tid] = list(resource_ids)
                task_explicit_eligible_map[tid] = False
            else:
                raw_el = _parse_token_list(
                    el_entry,
                    el_where,
                    allow_empty=False,
                    max_items=MAX_RESOURCES,
                )
                if not raw_el:
                    _err("EMPTY_ELIGIBLE_RESOURCES", f"Görev '{tid}' için eligible_resources boş olamaz.", el_where)
                resolved_set: set[str] = set()
                for ref in raw_el:
                    ref_key = ref.casefold()
                    if ref_key == drop_option_key:
                        _err(
                            "DROP_POLICY_VIOLATION",
                            f"eligible_resources içinde DROP seçeneği ('{ref}') kullanılamaz; allow_drop kullanın.",
                            el_where,
                            value=ref,
                        )
                    if ref_key not in resource_by_key:
                        _err(
                            "UNKNOWN_FOREIGN_KEY",
                            f"Görev '{tid}' eligible_resources içinde bilinmeyen kaynak: '{ref}'.",
                            el_where,
                            value=ref,
                        )
                    canon_res = resource_by_key[ref_key]
                    if ref != canon_res:
                        _err(
                            "ID_COLLISION",
                            f"Görev '{tid}' eligible_resources referansı ('{ref}') kanonik kaynak kimliği ('{canon_res}') ile büyük/küçük harf açısından uyuşmuyor.",
                            el_where,
                            value=ref,
                        )
                    resolved_set.add(canon_res)
                task_eligible_real_map[tid] = [r for r in resource_ids if r in resolved_set]
                task_explicit_eligible_map[tid] = True
        else:
            task_eligible_real_map[tid] = list(resource_ids)
            task_explicit_eligible_map[tid] = False

    # 4. Parse costs
    cost_file = files_map["costs"]
    cost_sheet = sheets_map["costs"]
    cost_matrix: dict[str, dict[str, float]] = {t: {} for t in task_ids}
    seen_cost_pairs: set[tuple[str, str]] = set()

    for rec in table_records["costs"]:
        ct_entry = rec["task_id"]
        ct_where = {
            "file": cost_file,
            "sheet": cost_sheet,
            "row": ct_entry.row,
            "column": ct_entry.column,
            "cell": ct_entry.cell,
            "field": "task_id",
        }
        ref_tid = _parse_identifier(ct_entry, ct_where, allow_empty=False)
        assert ref_tid is not None
        tkey = ref_tid.casefold()
        if tkey not in task_by_key:
            _err(
                "UNKNOWN_FOREIGN_KEY",
                f"Costs tablosunda bilinmeyen görev referansı: '{ref_tid}'.",
                ct_where,
                value=ct_entry.value,
            )
        canon_tid = task_by_key[tkey]
        if ref_tid != canon_tid:
            _err(
                "ID_COLLISION",
                f"Costs tablosundaki görev referansı ('{ref_tid}') kanonik kimlik ('{canon_tid}') ile uyuşmuyor.",
                ct_where,
                value=ct_entry.value,
            )

        cr_entry = rec["resource_id"]
        cr_where = {
            "file": cost_file,
            "sheet": cost_sheet,
            "row": cr_entry.row,
            "column": cr_entry.column,
            "cell": cr_entry.cell,
            "field": "resource_id",
        }
        ref_rid = _parse_identifier(cr_entry, cr_where, allow_empty=False)
        assert ref_rid is not None
        rkey = ref_rid.casefold()
        if rkey == drop_option_key:
            _err(
                "DROP_POLICY_VIOLATION",
                f"Costs tablosunda DROP seçeneği ('{ref_rid}') kullanılamaz; görev drop_penalty alanını kullanın.",
                cr_where,
                value=cr_entry.value,
            )
        if rkey not in resource_by_key:
            _err(
                "UNKNOWN_FOREIGN_KEY",
                f"Costs tablosunda bilinmeyen kaynak referansı: '{ref_rid}'.",
                cr_where,
                value=cr_entry.value,
            )
        canon_rid = resource_by_key[rkey]
        if ref_rid != canon_rid:
            _err(
                "ID_COLLISION",
                f"Costs tablosundaki kaynak referansı ('{ref_rid}') kanonik kimlik ('{canon_rid}') ile uyuşmuyor.",
                cr_where,
                value=cr_entry.value,
            )

        pair = (canon_tid, canon_rid)
        if pair in seen_cost_pairs:
            _err(
                "DUPLICATE_COST_ENTRY",
                f"Görev '{canon_tid}' ve kaynak '{canon_rid}' için yinelenen maliyet satırı.",
                cr_where,
                value=cr_entry.value,
            )
        seen_cost_pairs.add(pair)

        if canon_rid not in task_eligible_real_map[canon_tid]:
            _err(
                "INELIGIBLE_COST_ENTRY",
                f"Görev '{canon_tid}' için uygun olmayan '{canon_rid}' kaynağına maliyet tanımlanamaz.",
                cr_where,
                value=cr_entry.value,
            )

        c_entry = rec["cost"]
        c_where = {
            "file": cost_file,
            "sheet": cost_sheet,
            "row": c_entry.row,
            "column": c_entry.column,
            "cell": c_entry.cell,
            "field": "cost",
        }
        cost_val = _parse_finite_decimal(c_entry, c_where, required=True)
        assert cost_val is not None
        cost_matrix[canon_tid][canon_rid] = cost_val

    # 5. Verify cost completeness for all eligible (task, resource) pairs and construct deterministic task_eligibility
    task_eligibility: dict[str, list[str]] = {}
    for tid in task_ids:
        eligible_real = task_eligible_real_map[tid]
        ordered_costs: dict[str, float] = {}
        for rid in eligible_real:
            if rid not in cost_matrix[tid]:
                _err(
                    "MISSING_COST_ENTRY",
                    f"Görev '{tid}' ve uygun kaynak '{rid}' için maliyet satırı eksik.",
                    {"file": cost_file, "sheet": cost_sheet, "field": "cost"},
                    value=f"{tid}:{rid}",
                )
            ordered_costs[rid] = cost_matrix[tid][rid]
        cost_matrix[tid] = ordered_costs
        opts = list(eligible_real)
        if drop_enabled and task_allow_drop_map[tid]:
            opts.append(drop_option)
        task_eligibility[tid] = opts

    if not drop_enabled:
        total_cap = sum(capacities.values())
        if total_cap < len(task_ids):
            _err(
                "DROP_POLICY_VIOLATION",
                f"drop_enabled=false iken toplam kapasite ({total_cap}) görev sayısından ({len(task_ids)}) küçük olamaz.",
                {"file": res_file, "sheet": res_sheet, "field": "capacity"},
            )

    # 6. Build canonical ResourceAllocationProblem through strict intake()
    intake_payload: dict[str, Any] = {
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "objective": "total_cost",
        "tasks": task_ids,
        "resources": resource_ids,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "drop_enabled": drop_enabled,
        "drop_option": drop_option,
        "task_eligibility": task_eligibility,
    }
    if drop_penalties_map:
        intake_payload["drop_penalties"] = drop_penalties_map
    if has_any_required_skills:
        intake_payload["required_skills"] = required_skills_map
    if has_any_resource_skills:
        intake_payload["available_skills"] = available_skills_map
    if has_any_task_workload:
        intake_payload["task_workload"] = task_workload_map
    if min_workload_map:
        intake_payload["min_workload"] = min_workload_map
    if max_workload_map:
        intake_payload["max_workload"] = max_workload_map

    modeled = intake(intake_payload, strict=True)
    if modeled.status != "READY" or not isinstance(modeled.canonical_problem, ResourceAllocationProblem):
        reason = "; ".join(modeled.classification_reasons) if modeled.classification_reasons else "Model doğrulaması başarısız."
        _err("CANONICAL_VALIDATION_ERROR", reason, {"file": "yükleme"})
        raise AssertionError

    problem = modeled.canonical_problem
    sha_hex = canonical_sha256_hex(problem)
    digest_str = f"{HASH_DOMAIN_PREFIX}{sha_hex}"

    canonical_tables: dict[str, list[dict[str, Any]]] = {}
    for kind in ALL_TABLES:
        rows = []
        for rec in table_records.get(kind, []):
            row_dict = {col: entry.value for col, entry in rec.items()}
            rows.append(row_dict)
        canonical_tables[kind] = rows

    if not canonical_tables.get("metadata"):
        canonical_tables["metadata"] = [{
            "schema_version": SCHEMA_VERSION,
            "problem_id": problem.problem_id,
            "drop_enabled": problem.drop_enabled,
            "drop_option": problem.drop_option,
        }]

    return P2AIngestionResult(
        valid=True,
        schema_version=SCHEMA_VERSION,
        canonical_problem=problem,
        canonical_sha256=sha_hex,
        canonical_digest=digest_str,
        hash_domain=HASH_DOMAIN_PREFIX,
        counts={
            "resources": len(resource_ids),
            "tasks": len(task_ids),
            "costs": len(table_records["costs"]),
        },
        canonical_tables=canonical_tables,
        issues=[],
    )


def ingest_p2a_csv(
    files: Mapping[str, tuple[str, bytes] | bytes],
) -> P2AIngestionResult:
    """Ingest a 3-table (+ optional metadata) CSV bundle into canonical ResourceAllocationProblem."""
    if not isinstance(files, Mapping):
        _err("INVALID_IMPORT_SCHEMA", "CSV girdisi tablo eşlemesi (dict) olmalıdır.", {"file": "yükleme"}, status=400)
    unknown_tables = sorted(set(files) - set(ALL_TABLES))
    if unknown_tables:
        _err(
            "INVALID_IMPORT_SCHEMA",
            f"Bilinmeyen CSV tablo anahtarı: {', '.join(unknown_tables)}.",
            {"file": "yükleme"},
            status=400,
        )
    for req in MANDATORY_TABLES:
        if req not in files:
            _err("INVALID_IMPORT_SCHEMA", f"Zorunlu '{req}' CSV tablosu eksik.", {"file": f"{req}.csv"}, status=400)

    budget = IngestionBudget()
    parsed_tables: dict[str, list[list[_CellEntry]]] = {}
    files_map: dict[str, str] = {}
    sheets_map: dict[str, str | None] = {}

    for kind in ALL_TABLES:
        if kind not in files:
            continue
        item = files[kind]
        if isinstance(item, tuple) and len(item) == 2:
            raw_name, raw_bytes = item
            filename = _safe_filename(str(raw_name))
            if not filename.lower().endswith(".csv"):
                _err("INVALID_IMPORT_SCHEMA", "CSV dosyası .csv uzantılı olmalıdır.", {"file": filename}, status=400)
        elif isinstance(item, (bytes, bytearray)):
            filename = f"{kind}.csv"
            raw_bytes = bytes(item)
        else:
            _err("INVALID_IMPORT_SCHEMA", f"'{kind}' için geçerli CSV verisi bekleniyor.", {"file": f"{kind}.csv"}, status=400)
            raise AssertionError

        parsed_tables[kind] = _read_csv_table(raw_bytes, kind, filename, budget)
        files_map[kind] = filename
        sheets_map[kind] = kind

    return _build_canonical_from_tables(parsed_tables, files_map=files_map, sheets_map=sheets_map)


def ingest_p2a_xlsx(
    workbook: tuple[str, bytes] | bytes,
) -> P2AIngestionResult:
    """Ingest a multi-sheet XLSX workbook into canonical ResourceAllocationProblem."""
    if isinstance(workbook, tuple) and len(workbook) == 2:
        raw_name, raw_bytes = workbook
        filename = _safe_filename(str(raw_name))
        if not filename.lower().endswith(".xlsx"):
            _err("INVALID_IMPORT_SCHEMA", "Excel dosyası .xlsx uzantılı olmalıdır.", {"file": filename}, status=400)
    elif isinstance(workbook, (bytes, bytearray)):
        filename = "workbook.xlsx"
        raw_bytes = bytes(workbook)
    else:
        _err("INVALID_IMPORT_SCHEMA", "Geçerli bir .xlsx dosyası bekleniyor.", {"file": "workbook.xlsx"}, status=400)
        raise AssertionError

    budget = IngestionBudget()
    parsed_tables = _read_xlsx_tables(raw_bytes, filename, budget)
    files_map = {kind: filename for kind in parsed_tables}
    sheets_map = {kind: kind for kind in parsed_tables}
    return _build_canonical_from_tables(parsed_tables, files_map=files_map, sheets_map=sheets_map)


def _strict_json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"Yinelenen JSON anahtarı: {k}")
        result[k] = v
    return result


def ingest_p2a_json(
    payload: str | bytes | Mapping[str, Any],
    *,
    filename: str = "payload.json",
) -> P2AIngestionResult:
    """Ingest a QITBusinessIngestionV1 structured JSON/dict payload into canonical ResourceAllocationProblem."""
    safe_file = _safe_filename(filename)
    data: Mapping[str, Any]
    if isinstance(payload, (str, bytes, bytearray)):
        raw_bytes = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        _check_file_size(raw_bytes, safe_file)
        try:
            text = raw_bytes.decode("utf-8-sig")
            parsed = json.loads(
                text,
                object_pairs_hook=_strict_json_pairs,
                parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"Geçersiz JSON sabiti: {c}")),
            )
        except (UnicodeDecodeError, ValueError) as exc:
            _err("INVALID_JSON_FORMAT", f"Geçerli JSON bekleniyor: {exc}", {"file": safe_file})
            raise AssertionError from exc
        if not isinstance(parsed, Mapping):
            _err("INVALID_IMPORT_SCHEMA", "JSON kök nesnesi sözlük (dict) olmalıdır.", {"file": safe_file})
        data = parsed
    elif isinstance(payload, Mapping):
        data = payload
    else:
        _err("INVALID_IMPORT_SCHEMA", "JSON verisi sözlük veya JSON metni olmalıdır.", {"file": safe_file})
        raise AssertionError

    unknown_keys = sorted(set(data) - set(ALL_TABLES))
    if unknown_keys:
        _err(
            "INVALID_IMPORT_SCHEMA",
            f"JSON içinde bilinmeyen üst düzey tablo anahtarı: {', '.join(unknown_keys)}.",
            {"file": safe_file},
        )
    for req in MANDATORY_TABLES:
        if req not in data:
            _err("INVALID_IMPORT_SCHEMA", f"Zorunlu '{req}' tablosu eksik.", {"file": safe_file, "sheet": req})

    budget = IngestionBudget()
    tables: dict[str, list[list[_CellEntry]]] = {}
    files_map: dict[str, str] = {}
    sheets_map: dict[str, str | None] = {}

    for kind in ALL_TABLES:
        if kind not in data or data[kind] is None:
            continue
        raw_table = data[kind]
        if kind == "metadata" and isinstance(raw_table, Mapping):
            raw_rows = [raw_table]
        elif isinstance(raw_table, list):
            raw_rows = raw_table
        else:
            _err(
                "INVALID_IMPORT_SCHEMA",
                f"'{kind}' tablosu kayıt listesi olmalıdır.",
                {"file": safe_file, "sheet": kind, "row": 1},
            )
            raise AssertionError

        if not raw_rows:
            _err(
                "INVALID_IMPORT_SCHEMA",
                f"'{kind}' tablosu boş olamaz.",
                {"file": safe_file, "sheet": kind, "row": 1},
            )
        if len(raw_rows) > ROW_LIMITS[kind]:
            _err(
                "INVALID_IMPORT_SCHEMA" if kind == "metadata" else "IMPORT_ROW_LIMIT",
                f"'{kind}' tablosu satır sınırını ({ROW_LIMITS[kind]}) aşıyor.",
                {"file": safe_file, "sheet": kind, "row": ROW_LIMITS[kind] + 2},
                status=422 if kind == "metadata" else 413,
            )

        if not isinstance(raw_rows[0], Mapping) or not raw_rows[0]:
            _err(
                "INVALID_ROW_SHAPE",
                f"'{kind}' tablosu satırları boş olmayan nesne (dict) olmalıdır.",
                {"file": safe_file, "sheet": kind, "row": 2},
            )

        header_keys = list(raw_rows[0].keys())
        header_entries: list[_CellEntry] = []
        for col_idx, hk in enumerate(header_keys, 1):
            col_letter = get_column_letter(col_idx)
            coord = f"{col_letter}1"
            budget.check_cell(hk, {"file": safe_file, "sheet": kind, "row": 1, "column": str(hk), "cell": coord})
            header_entries.append(
                _CellEntry(
                    value=hk,
                    raw_type="s",
                    raw_token=str(hk),
                    row=1,
                    col_index=col_idx,
                    column=str(hk),
                    cell=coord,
                )
            )
        table_rows: list[list[_CellEntry]] = [header_entries]

        for row_offset, item in enumerate(raw_rows, 2):
            if not isinstance(item, Mapping) or list(item.keys()) != header_keys:
                _err(
                    "INVALID_ROW_SHAPE",
                    f"'{kind}' tablosunda tüm kayıtlar aynı başlık anahtarlarına sahip olmalıdır.",
                    {"file": safe_file, "sheet": kind, "row": row_offset, "cell": f"A{row_offset}"},
                )
            row_entries: list[_CellEntry] = []
            for col_idx, hk in enumerate(header_keys, 1):
                col_letter = get_column_letter(col_idx)
                coord = f"{col_letter}{row_offset}"
                val = item[hk]
                where = {"file": safe_file, "sheet": kind, "row": row_offset, "column": str(hk), "cell": coord}
                budget.check_cell(val, where)
                if isinstance(val, bool):
                    r_type = "b"
                elif isinstance(val, (int, float)):
                    r_type = "n"
                elif val is None:
                    r_type = "empty"
                else:
                    r_type = "json"
                row_entries.append(
                    _CellEntry(
                        value=val,
                        raw_type=r_type,
                        raw_token=str(val) if val is not None else None,
                        row=row_offset,
                        col_index=col_idx,
                        column=str(hk),
                        cell=coord,
                    )
                )
            table_rows.append(row_entries)

        tables[kind] = table_rows
        files_map[kind] = safe_file
        sheets_map[kind] = kind

    return _build_canonical_from_tables(tables, files_map=files_map, sheets_map=sheets_map)


def ingest_p2a(
    source: Mapping[str, Any] | tuple[str, bytes] | bytes | str,
) -> P2AIngestionResult:
    """Unified entry point dispatching CSV bundle, XLSX workbook, or JSON payload."""
    if isinstance(source, tuple) and len(source) == 2:
        return ingest_p2a_xlsx(source)
    if isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        if raw.startswith(b"PK\x03\x04"):
            return ingest_p2a_xlsx(raw)
        return ingest_p2a_json(raw)
    if isinstance(source, str):
        return ingest_p2a_json(source)
    if isinstance(source, Mapping):
        if set(source) == {"workbook"}:
            return ingest_p2a_xlsx(source["workbook"])
        sample_val = next(iter(source.values()), None)
        if isinstance(sample_val, (bytes, bytearray, tuple)):
            return ingest_p2a_csv(source)
        return ingest_p2a_json(source)
    _err("INVALID_IMPORT_SCHEMA", "Desteklenmeyen P2-A girdi türü.", {"file": "yükleme"}, status=400)
    raise AssertionError


def export_p2a_csv_bundle(payload: Mapping[str, Any]) -> dict[str, tuple[str, bytes]]:
    """Serialize a tabular QITBusinessIngestionV1 dict into a deterministic CSV bundle (for testing/templates)."""
    out_files: dict[str, tuple[str, bytes]] = {}
    for kind in ALL_TABLES:
        if kind not in payload or payload[kind] is None:
            continue
        raw_rows = [payload[kind]] if (kind == "metadata" and isinstance(payload[kind], Mapping)) else payload[kind]
        if not raw_rows:
            continue
        headers = list(raw_rows[0].keys())
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(headers)
        for row in raw_rows:
            formatted: list[str] = []
            for h in headers:
                v = row.get(h)
                if v is None:
                    formatted.append("")
                elif isinstance(v, bool):
                    formatted.append("true" if v else "false")
                elif isinstance(v, (list, tuple)):
                    formatted.append(", ".join(str(x) for x in v))
                else:
                    formatted.append(str(v))
            writer.writerow(formatted)
        out_files[kind] = (f"{kind}.csv", ("\ufeff" + buf.getvalue()).encode("utf-8"))
    return out_files


def export_p2a_xlsx_bytes(payload: Mapping[str, Any]) -> bytes:
    """Serialize a tabular QITBusinessIngestionV1 dict into a deterministic XLSX workbook."""
    book = Workbook()
    book.remove(book.active)
    for kind in ALL_TABLES:
        if kind not in payload or payload[kind] is None:
            continue
        raw_rows = [payload[kind]] if (kind == "metadata" and isinstance(payload[kind], Mapping)) else payload[kind]
        if not raw_rows:
            continue
        headers = list(raw_rows[0].keys())
        sheet = book.create_sheet(kind)
        sheet.append(headers)
        for row in raw_rows:
            formatted: list[Any] = []
            for h in headers:
                v = row.get(h)
                if isinstance(v, (list, tuple)):
                    formatted.append(", ".join(str(x) for x in v))
                else:
                    formatted.append(v)
            sheet.append(formatted)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


_worker_lock = threading.Lock()
_worker_active = False


def _apply_worker_rlimits() -> None:
    """Apply per-subprocess CPU time (5s/6s) and virtual address space (512 MiB) limits on Linux."""
    _os_resource.setrlimit(_os_resource.RLIMIT_CPU, (5, 6))
    _os_resource.setrlimit(_os_resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    prefer_oom_victim()


async def ingest_p2a_isolated(
    source: Mapping[str, tuple[str, bytes]] | tuple[str, bytes] | bytes | str | Mapping[str, Any],
) -> dict[str, Any]:
    """Run P2-A ingestion in an isolated subprocess with Linux RLIMIT_CPU and RLIMIT_AS."""
    global _worker_active
    with _worker_lock:
        if _worker_active:
            raise P2AIngestionError("IMPORT_BUSY", "Başka bir içe aktarma işlemi devam ediyor.", status=429)
        _worker_active = True
    proc = None
    try:
        if isinstance(source, Mapping) and all(isinstance(v, tuple) and len(v) == 2 for v in source.values()):
            req_payload = {
                "files": {
                    key: {"name": name, "data": base64.b64encode(data).decode("ascii")}
                    for key, (name, data) in source.items()
                }
            }
        elif isinstance(source, tuple) and len(source) == 2:
            name, data = source
            req_payload = {
                "files": {
                    "workbook": {"name": name, "data": base64.b64encode(data).decode("ascii")}
                }
            }
        elif isinstance(source, (bytes, bytearray)):
            req_payload = {"raw": base64.b64encode(bytes(source)).decode("ascii")}
        elif isinstance(source, str):
            req_payload = {"json_str": source}
        elif isinstance(source, Mapping):
            req_payload = {"json_str": json.dumps(source, ensure_ascii=False)}
        else:
            raise P2AIngestionError("INVALID_IMPORT_SCHEMA", "Desteklenmeyen P2-A girdi türü.", status=400)

        payload = json.dumps(req_payload, separators=(",", ":")).encode("utf-8")
        launch = asyncio.create_task(
            asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "qit_solver.business.p2a_ingestion",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                preexec_fn=_apply_worker_rlimits,
                start_new_session=True,
                env=child_environment({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}),
            )
        )
        try:
            proc = await asyncio.shield(launch)
        except asyncio.CancelledError:
            proc = await launch
            raise
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(payload), 10)
        except asyncio.TimeoutError:
            raise P2AIngestionError(
                "IMPORT_RESOURCE_LIMIT",
                "İçe aktarma zaman aşımı sınırını aştı.",
                status=413,
            ) from None
        if proc.returncode != 0:
            if proc.returncode == -signal.SIGXCPU or b"MemoryError" in stderr or b"Cannot allocate memory" in stderr:
                raise P2AIngestionError(
                    "IMPORT_RESOURCE_LIMIT",
                    "İçe aktarma alt-süreç CPU veya bellek sınırını aştı.",
                    status=413,
                )
            raise P2AIngestionError("INTERNAL_ERROR", "İçe aktarma alt-süreci beklenmeyen şekilde sonlandı.", status=500)
        try:
            response = json.loads(stdout)
        except (ValueError, UnicodeDecodeError):
            raise P2AIngestionError("INTERNAL_ERROR", "İçe aktarma alt-süreç çıktısı okunamadı.", status=500) from None
        if not response.get("ok"):
            issue = response.get("issue") or {}
            err = P2AIngestionError(
                response.get("code", "INVALID_IMPORT"),
                issue.get("message", "İçe aktarma hatası."),
                status=response.get("status", 422),
                file=issue.get("file", "yükleme"),
                sheet=issue.get("sheet"),
                row=issue.get("row"),
                column=issue.get("column"),
                cell=issue.get("cell"),
                field=issue.get("field"),
                value=issue.get("value_preview"),
            )
            err.issue = issue
            err.issues = [issue]
            raise err
        return response["result"]
    finally:
        if proc is not None and proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()
        with _worker_lock:
            _worker_active = False


def _worker_main() -> None:
    try:
        request = json.load(sys.stdin)
        if "files" in request:
            files = {
                key: (item["name"], base64.b64decode(item["data"], validate=True))
                for key, item in request["files"].items()
            }
            res = ingest_p2a(files)
        elif "raw" in request:
            raw = base64.b64decode(request["raw"], validate=True)
            res = ingest_p2a(raw)
        elif "json_str" in request:
            res = ingest_p2a(request["json_str"])
        else:
            raise P2AIngestionError("INVALID_IMPORT_SCHEMA", "Geçersiz işçi istek yapısı.", status=400)
        payload: dict[str, Any] = {"ok": True, "result": res.to_dict()}
    except P2AIngestionError as exc:
        payload = {"ok": False, "status": exc.status, "code": exc.code, "issue": exc.issue}
    except MemoryError:
        err = P2AIngestionError(
            "IMPORT_RESOURCE_LIMIT",
            "İçe aktarma bellek sınırı aşıldı.",
            status=413,
        )
        payload = {"ok": False, "status": 413, "code": err.code, "issue": err.issue}
    except Exception:
        err = P2AIngestionError(
            "INTERNAL_ERROR",
            "İçe aktarma işçisi tamamlanamadı.",
            status=500,
        )
        payload = {"ok": False, "status": 500, "code": err.code, "issue": err.issue}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    _worker_main()
