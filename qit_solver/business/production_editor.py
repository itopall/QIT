"""Strict calendar editor wire validation; no solver work or snapshot mutation."""
from __future__ import annotations

import re
import uuid

from qit_solver.exceptions import ProblemValidationError
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import MAX_AVAILABLE, MAX_INTERVALS, MAX_MAINTENANCE, MAX_SAFE_TIME

INTEGER = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)


class EditorError(Exception):
    def __init__(self, code: str, status: int, issue: dict | None = None):
        self.code, self.status, self.issue = code, status, issue


def _issue(code: str, message: str, *, machine_id=None, kind=None, row_id=None,
           index=None, field="calendar", previous_index=None) -> None:
    raise EditorError(code, 422, {
        "machine_id": machine_id, "kind": kind, "row_id": row_id,
        "index": index, "field": field, "code": code, "message": message,
        "previous_index": previous_index,
    })


def _integer(value: object, *, positive=False, **where) -> int:
    if not isinstance(value, str):
        raise EditorError("INVALID_REQUEST", 400)
    if len(value) > 16 or not INTEGER.fullmatch(value) or int(value) > MAX_SAFE_TIME:
        _issue("EDITOR_INVALID_FIELD", "Güvenli kanonik tamsayı gerekli.", **where)
    number = int(value)
    if positive and number == 0:
        _issue("EDITOR_INVALID_FIELD", "Pozitif tamsayı gerekli.", **where)
    return number


def _uuid(value: object) -> bool:
    try:
        return isinstance(value, str) and str(uuid.UUID(value, version=4)) == value
    except (ValueError, AttributeError, TypeError):
        return False


def manual_problem(raw: object) -> dict:
    if not isinstance(raw, dict) or not {"problem_id", "jobs", "machines", "processing_times"} <= set(raw):
        raise EditorError("INVALID_REQUEST", 400)
    if set(raw) - {"problem_id", "jobs", "machines", "processing_times",
                   "job_eligibility", "release_times", "due_dates"}:
        raise EditorError("INVALID_REQUEST", 400)
    data = dict(raw)
    data["problem_type"] = "parallel_machine_scheduling"
    if not isinstance(data["processing_times"], dict):
        raise EditorError("INVALID_REQUEST", 400)
    durations = {}
    for job, row in data["processing_times"].items():
        if not isinstance(row, dict):
            raise EditorError("INVALID_REQUEST", 400)
        durations[job] = {machine: _integer(value, positive=True, machine_id=machine,
                                           field="processing_times")
                          for machine, value in row.items()}
    data["processing_times"] = durations
    for field in ("release_times", "due_dates"):
        if field in data:
            if not isinstance(data[field], dict):
                raise EditorError("INVALID_REQUEST", 400)
            data[field] = {job: _integer(value, field=field) for job, value in data[field].items()}
    try:
        return parse_problem_dict(data).to_dict()
    except ProblemValidationError as exc:
        _issue("EDITOR_INVALID_FIELD", str(exc))


def preview_problem(source: dict, payload: dict) -> dict:
    if set(payload) != {"edit_id", "session_epoch", "editor_revision", "horizon", "time_unit", "machine_calendars"}:
        raise EditorError("INVALID_REQUEST", 400)
    if payload["time_unit"] != "minute":
        _issue("EDITOR_INVALID_FIELD", "time_unit yalnız minute olabilir.", field="time_unit")
    horizon = _integer(payload["horizon"], positive=True, field="horizon")
    raw = payload["machine_calendars"]
    machines = source["machines"]
    if not isinstance(raw, dict):
        raise EditorError("INVALID_REQUEST", 400)
    if set(raw) != set(machines):
        _issue("EDITOR_INVALID_FIELD", "Takvim makine kümesi eşleşmiyor.")
    calendars = {}
    total = 0
    seen_rows = set()
    for machine in machines:
        calendar = raw[machine]
        if not isinstance(calendar, dict) or set(calendar) != {"available", "maintenance"}:
            raise EditorError("INVALID_REQUEST", 400)
        converted = {}
        for kind, limit in (("available", MAX_AVAILABLE), ("maintenance", MAX_MAINTENANCE)):
            rows = calendar[kind]
            if not isinstance(rows, list):
                raise EditorError("INVALID_REQUEST", 400)
            intervals = []
            previous_end = -1
            for index, row in enumerate(rows):
                if not isinstance(row, dict) or set(row) != {"row_id", "start", "end"} or not _uuid(row["row_id"]):
                    raise EditorError("INVALID_REQUEST", 400)
                row_id = row["row_id"]
                if row_id in seen_rows:
                    raise EditorError("INVALID_REQUEST", 400)
                seen_rows.add(row_id)
                where = {"machine_id": machine, "kind": kind, "row_id": row_id, "index": index}
                start = _integer(row["start"], field="start", **where)
                end = _integer(row["end"], field="end", **where)
                if start < previous_end:
                    _issue("EDITOR_INVALID_FIELD", "Aralık sırasız veya çakışıyor.",
                           field="start", previous_index=index - 1, **where)
                if start >= end:
                    _issue("EDITOR_INVALID_FIELD", "Bitiş başlangıçtan büyük olmalı.", field="end", **where)
                if end > horizon:
                    _issue("EDITOR_INVALID_FIELD", "Aralık ufku aşıyor.", field="end", **where)
                if index >= limit:
                    _issue("EDITOR_INTERVAL_LIMIT", "Makine/tür aralık sınırı aşıldı.", **where)
                total += 1
                if total > MAX_INTERVALS:
                    _issue("EDITOR_INTERVAL_LIMIT", "Toplam aralık sınırı aşıldı.", **where)
                intervals.append([start, end])
                previous_end = end
            converted[kind] = intervals
        for index, (left, right) in enumerate(converted["maintenance"]):
            if not any(a <= left < right <= b for a, b in converted["available"]):
                row = calendar["maintenance"][index]
                _issue("EDITOR_INVALID_FIELD", "Bakım tek available aralığında olmalı.",
                       machine_id=machine, kind="maintenance", row_id=row["row_id"],
                       index=index, field="calendar")
        calendars[machine] = converted
    problem = dict(source)
    problem.update(machine_calendars=calendars, horizon=horizon, time_unit="minute")
    try:
        return parse_problem_dict(problem).to_dict()
    except ProblemValidationError as exc:
        _issue("EDITOR_INVALID_FIELD", str(exc))
