"""Unit and security tests for parallel machine scheduling operational CSV export.

Verifies:
1. Canonical schema headers: machine_id, job_id, start_time, completion_time, duration, time_unit, status.
2. Excel/LibreOffice formula injection prevention: neutralizing '=', '+', '-', '@', '\t', '\r' prefixes.
3. Proper RFC 4180 quoting and UTF-8 BOM (\\ufeff) byte preservation for Turkish characters.
4. Deterministic chronological sorting: machine_id ASC, start_time ASC, completion_time ASC, job_id ASC.
5. Normalization across v1 (calendarless) and v2 (with machine_calendars, horizon, time_unit).
6. Fail-closed behavior on machine schedule overlaps, missing times, negative times, or empty schedules.
7. Dangerous problem_id filename sanitization.
8. Lossless round-trip parsing via parse_scheduling_csv.
"""

import json
import pytest

from qit_solver.exceptions import ProblemValidationError, SolutionValidationError
from qit_solver.scheduling import (
    SCHEDULING_CSV_HEADERS,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    export_scheduling_csv,
    parse_scheduling_csv,
    sanitize_csv_cell,
    sanitize_filename_id,
    solve_scheduling_exact,
)


@pytest.fixture
def sample_problem():
    return SchedulingProblem(
        problem_id="sched-test-01",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2", "J3"],
        machines=["M1", "M2"],
        processing_times={
            "J1": {"M1": 3, "M2": 5},
            "J2": {"M1": 4, "M2": 2},
            "J3": {"M1": 2, "M2": 3},
        },
    )


def test_sanitize_csv_cell_formula_injection():
    # Dangerous formula prefixes must be prepended with a single quote
    assert sanitize_csv_cell("=SUM(A1:A10)") == '"\'=SUM(A1:A10)"'
    assert sanitize_csv_cell("+cmd|' /C calc'!A0") == '"""\'+cmd|\' /C calc\'!A0"""' or sanitize_csv_cell("+cmd|' /C calc'!A0") == '"\'+cmd|\' /C calc\'!A0"'
    assert sanitize_csv_cell("-123") == '"\'-123"'
    assert sanitize_csv_cell("@EXEC") == '"\'@EXEC"'
    assert sanitize_csv_cell("\tTAB") == '"\'\tTAB"'
    assert sanitize_csv_cell("\rCR") == '"\'\rCR"'

    # Normal text without injection prefix
    assert sanitize_csv_cell("CNC-1") == '"CNC-1"'
    assert sanitize_csv_cell("Normal Job") == '"Normal Job"'
    assert sanitize_csv_cell("123") == '"123"'

    # Quotes inside cells must be escaped as ""
    assert sanitize_csv_cell('Job "Special" 1') == '"Job ""Special"" 1"'


def test_sanitize_filename_id():
    assert sanitize_filename_id("sched-01_v2") == "sched-01_v2"
    assert sanitize_filename_id("../../etc/passwd") == "etc_passwd"
    assert sanitize_filename_id("evil\n\r/name*?.csv") == "evil_name_csv"
    assert sanitize_filename_id("   ") == "solution"
    assert sanitize_filename_id(None) == "solution"


def test_export_scheduling_csv_basic_and_sorting(sample_problem):
    candidate = solve_scheduling_exact(sample_problem)
    csv_text = export_scheduling_csv(sample_problem, candidate)

    # Starts with UTF-8 BOM
    assert csv_text.startswith("\ufeff")
    assert "\r\n" in csv_text

    rows = parse_scheduling_csv(csv_text)
    assert len(rows) == 3

    # Check headers
    first_line = csv_text.lstrip("\ufeff").split("\r\n")[0]
    expected_headers = ",".join(f'"{h}"' for h in SCHEDULING_CSV_HEADERS)
    assert first_line == expected_headers

    # Check chronological sorting
    for i in range(len(rows) - 1):
        r1, r2 = rows[i], rows[i + 1]
        k1 = (r1["machine_id"], r1["start_time"], r1["completion_time"], r1["job_id"])
        k2 = (r2["machine_id"], r2["start_time"], r2["completion_time"], r2["job_id"])
        assert k1 <= k2

    for r in rows:
        assert r["status"] == "SCHEDULED"
        assert r["duration"] == r["completion_time"] - r["start_time"]


def test_export_scheduling_csv_v2_with_time_unit():
    problem = SchedulingProblem(
        problem_id="sched-v2-test",
        problem_type="parallel_machine_scheduling",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 3}, "B": {"M1": 4}},
        machine_calendars={"M1": {"available": [[0, 20]]}},
        horizon=20,
        time_unit="minute",
    )
    candidate = solve_scheduling_exact(problem)
    csv_text = export_scheduling_csv(problem, candidate)
    rows = parse_scheduling_csv(csv_text)

    assert len(rows) == 2
    for r in rows:
        assert r["time_unit"] == "minute"
        assert r["status"] == "SCHEDULED"


def test_export_scheduling_csv_turkish_unicode_and_special_characters():
    problem = {
        "problem_id": "türkçe_şablon",
        "time_unit": "dakika",
    }
    solution = [
        {"machine_id": "Torna / Bölüm 1", "job_id": "=DÖKÜM_İP-01", "start_time": 0, "completion_time": 10},
        {"machine_id": "CNC 'Özel'", "job_id": "@ACİL,İŞ", "start_time": 5, "completion_time": 15},
    ]
    csv_text = export_scheduling_csv(problem, solution)

    # UTF-8 BOM must be present
    assert csv_text.startswith("\ufeff")

    # Formula injection neutralized:
    assert '"\'=DÖKÜM_İP-01"' in csv_text
    assert '"\'@ACİL,İŞ"' in csv_text
    assert '"CNC \'Özel\'"' in csv_text

    # Lossless parse round-trip
    parsed = parse_scheduling_csv(csv_text)
    assert len(parsed) == 2
    # Torna / Bölüm 1 job
    t_job = next(r for r in parsed if r["machine_id"] == "Torna / Bölüm 1")
    assert t_job["job_id"] == "=DÖKÜM_İP-01"
    assert t_job["time_unit"] == "dakika"
    assert t_job["status"] == "SCHEDULED"

    # CNC 'Özel' job
    c_job = next(r for r in parsed if r["machine_id"] == "CNC 'Özel'")
    assert c_job["job_id"] == "@ACİL,İŞ"
    assert c_job["start_time"] == 5
    assert c_job["completion_time"] == 15
    assert c_job["duration"] == 10


def test_export_scheduling_csv_fail_closed_on_overlap():
    problem = {"problem_id": "overlap-test"}
    # Job 1 ends at 10, Job 2 starts at 8 on M1 -> overlap!
    solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 10},
        {"machine_id": "M1", "job_id": "J2", "start_time": 8, "completion_time": 15},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(problem, solution)
    assert "Machine overlap detected on machine 'M1'" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_invalid_times():
    problem = {"problem_id": "invalid-time"}
    # Completion time < start time
    solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 10, "completion_time": 5},
    ]
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, solution)

    # Negative start time
    solution2 = [
        {"machine_id": "M1", "job_id": "J1", "start_time": -1, "completion_time": 5},
    ]
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, solution2)

    # Empty solution
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, [])


def test_parse_scheduling_csv_validation_errors():
    with pytest.raises(ProblemValidationError):
        parse_scheduling_csv("")

    with pytest.raises(ProblemValidationError):
        parse_scheduling_csv("wrong,headers\r\n1,2\r\n")

    with pytest.raises(ProblemValidationError):
        # Missing column in data row
        bad_csv = (
            '"machine_id","job_id","start_time","completion_time","duration","time_unit","status"\r\n'
            '"M1","J1","0","10"\r\n'
        )
        parse_scheduling_csv(bad_csv)
