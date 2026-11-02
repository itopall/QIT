"""Unit and security tests for parallel machine scheduling operational CSV export.

Verifies:
1. Canonical schema headers: machine_id, job_id, start_time, completion_time, duration, time_unit, status.
2. Excel/LibreOffice formula injection prevention: neutralizing '=', '+', '-', '@', '\t', '\r' prefixes and leading apostrophes.
3. Lossless, reversible escaping round-trip via desanitize_csv_cell and parse_scheduling_csv.
4. Deterministic chronological sorting: machine_id ASC, start_time ASC, completion_time ASC, job_id ASC.
5. Canonical independent validation against full SchedulingProblem:
   - rejects missing jobs (problem.jobs coverage)
   - rejects duplicate jobs
   - rejects unknown jobs and unknown machines
   - rejects duration mismatches (duration != finish - start)
   - rejects processing time mismatches (finish != start + processing_time)
   - rejects machine overlaps and negative/inverted times
   - rejects invalid/infeasible solution packets
6. Trusted verified result boundary:
   - partial problem definitions require trusted_verified_result=True
   - still strictly enforces tabular invariants (job uniqueness, duration equality, no overlap)
7. Fail-closed parse validation in parse_scheduling_csv for corrupt or overlapping CSV data.
"""

import math
import pytest

from qit_solver.exceptions import ProblemValidationError, SolutionValidationError
from qit_solver.scheduling import (
    SCHEDULING_CSV_HEADERS,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    desanitize_csv_cell,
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


def test_sanitize_csv_cell_and_desanitize_roundtrip():
    # Dangerous formula triggers and leading apostrophe
    cases = [
        "=SUM(A1:A10)",
        "+cmd|' /C calc'!A0",
        "-123",
        "@EXEC",
        "\tTAB_VALUE",
        "\rCR_VALUE",
        "'CNC",             # Leading apostrophe in machine ID
        "'=SUM(A1)",         # Leading apostrophe before formula
        "''DOUBLE_QUOTE",
        "CNC-1",
        "Normal Job",
        "123",
        "Job with \"quotes\" inside",
    ]

    for original in cases:
        sanitized = sanitize_csv_cell(original)
        assert sanitized.startswith('"') and sanitized.endswith('"')
        # Simulate CSV unquoting (RFC 4180 unquote)
        unquoted = sanitized[1:-1].replace('""', '"')
        restored = desanitize_csv_cell(unquoted)
        assert restored == original, f"Lossless roundtrip failed for {original!r}: got {restored!r}"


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


def test_export_scheduling_csv_trusted_verified_boundary():
    # When full problem is provided, exports cleanly
    problem_full = SchedulingProblem(
        problem_id="sched-p-full",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
    )
    solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 5},
        {"machine_id": "M1", "job_id": "J2", "start_time": 5, "completion_time": 10},
    ]
    csv_full = export_scheduling_csv(problem_full, solution)
    assert len(parse_scheduling_csv(csv_full)) == 2

    # Partial problem without trusted_verified_result=True raises SolutionValidationError
    problem_partial = {"problem_id": "partial_p"}
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(problem_partial, solution)
    assert "trusted_verified_result=True" in str(exc_info.value)

    # Partial problem with trusted_verified_result=True succeeds
    csv_trusted = export_scheduling_csv(problem_partial, solution, trusted_verified_result=True)
    assert len(parse_scheduling_csv(csv_trusted)) == 2


def test_export_scheduling_csv_turkish_unicode_and_leading_apostrophe_roundtrip():
    # Problem with leading apostrophe and formula trigger in identifiers
    problem = {
        "problem_id": "türkçe_şablon",
        "time_unit": "dakika",
    }
    solution = [
        {"machine_id": "Torna / Bölüm 1", "job_id": "=DÖKÜM_İP-01", "start_time": 0, "completion_time": 10},
        {"machine_id": "'CNC-Özel", "job_id": "@ACİL,İŞ", "start_time": 5, "completion_time": 15},
        {"machine_id": "Pres", "job_id": "'=FORMULA_JOB", "start_time": 0, "completion_time": 4},
    ]
    csv_text = export_scheduling_csv(problem, solution, trusted_verified_result=True)

    # UTF-8 BOM must be present
    assert csv_text.startswith("\ufeff")

    # Formula injection neutralized:
    assert '"\'=DÖKÜM_İP-01"' in csv_text
    assert '"\'@ACİL,İŞ"' in csv_text
    assert '"\'\'CNC-Özel"' in csv_text
    assert '"\'\'=FORMULA_JOB"' in csv_text

    # Lossless parse round-trip
    parsed = parse_scheduling_csv(csv_text)
    assert len(parsed) == 3

    p_map = {r["job_id"]: r for r in parsed}
    assert "=DÖKÜM_İP-01" in p_map
    assert p_map["=DÖKÜM_İP-01"]["machine_id"] == "Torna / Bölüm 1"
    assert p_map["=DÖKÜM_İP-01"]["time_unit"] == "dakika"

    assert "@ACİL,İŞ" in p_map
    assert p_map["@ACİL,İŞ"]["machine_id"] == "'CNC-Özel"

    assert "'=FORMULA_JOB" in p_map
    assert p_map["'=FORMULA_JOB"]["machine_id"] == "Pres"


def test_export_scheduling_csv_fail_closed_on_missing_jobs(sample_problem):
    # sample_problem has jobs J1, J2, J3. Solution only has J1.
    partial_solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 3},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, partial_solution)
    assert "Missing jobs" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_duplicate_jobs(sample_problem):
    # J1 scheduled twice
    dup_solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 3},
        {"machine_id": "M2", "job_id": "J1", "start_time": 0, "completion_time": 5},
        {"machine_id": "M2", "job_id": "J2", "start_time": 5, "completion_time": 7},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, dup_solution)
    assert "Duplicate job" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_unknown_job_or_machine(sample_problem):
    # Unknown job J99
    bad_job_solution = [
        {"machine_id": "M1", "job_id": "J99", "start_time": 0, "completion_time": 3},
        {"machine_id": "M1", "job_id": "J2", "start_time": 3, "completion_time": 7},
        {"machine_id": "M2", "job_id": "J3", "start_time": 0, "completion_time": 3},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, bad_job_solution)
    assert "Unknown job" in str(exc_info.value)

    # Unknown machine M99
    bad_mac_solution = [
        {"machine_id": "M99", "job_id": "J1", "start_time": 0, "completion_time": 3},
        {"machine_id": "M1", "job_id": "J2", "start_time": 3, "completion_time": 7},
        {"machine_id": "M2", "job_id": "J3", "start_time": 0, "completion_time": 3},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, bad_mac_solution)
    assert "Unknown machine" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_duration_mismatch(sample_problem):
    # duration=999 while start=0, finish=3
    bad_duration_solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 3, "duration": 999},
        {"machine_id": "M1", "job_id": "J2", "start_time": 3, "completion_time": 7},
        {"machine_id": "M2", "job_id": "J3", "start_time": 0, "completion_time": 3},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, bad_duration_solution)
    assert "Duration mismatch" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_processing_time_inconsistency(sample_problem):
    # J1 on M1 takes 3 according to processing_times, but start=0, completion=10 (duration=10)
    inconsistent_solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 10},
        {"machine_id": "M1", "job_id": "J2", "start_time": 10, "completion_time": 14},
        {"machine_id": "M2", "job_id": "J3", "start_time": 0, "completion_time": 3},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(sample_problem, inconsistent_solution)
    assert "Completion time inconsistency" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_overlap():
    problem = {"problem_id": "overlap-test"}
    # Job 1 ends at 10, Job 2 starts at 8 on M1 -> overlap!
    solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 10},
        {"machine_id": "M1", "job_id": "J2", "start_time": 8, "completion_time": 15},
    ]
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(problem, solution, trusted_verified_result=True)
    assert "Machine overlap detected on machine 'M1'" in str(exc_info.value)


def test_export_scheduling_csv_fail_closed_on_invalid_times():
    problem = {"problem_id": "invalid-time"}
    # Completion time < start time
    solution = [
        {"machine_id": "M1", "job_id": "J1", "start_time": 10, "completion_time": 5},
    ]
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, solution, trusted_verified_result=True)

    # Negative start time
    solution2 = [
        {"machine_id": "M1", "job_id": "J1", "start_time": -1, "completion_time": 5},
    ]
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, solution2, trusted_verified_result=True)

    # Empty solution
    with pytest.raises(SolutionValidationError):
        export_scheduling_csv(problem, [])


def test_export_scheduling_csv_fail_closed_on_invalid_packet():
    problem = {"problem_id": "packet-test"}
    invalid_packet = {
        "analysis": {
            "validation_status": "INVALID",
            "is_feasible": False,
        },
        "solution": [
            {"machine_id": "M1", "job_id": "J1", "start_time": 0, "completion_time": 5},
        ],
    }
    with pytest.raises(SolutionValidationError) as exc_info:
        export_scheduling_csv(problem, invalid_packet, trusted_verified_result=True)
    assert "validation_status=INVALID" in str(exc_info.value)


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

    with pytest.raises(ProblemValidationError) as exc_info:
        # Duplicate job in CSV
        dup_csv = (
            '"machine_id","job_id","start_time","completion_time","duration","time_unit","status"\r\n'
            '"M1","J1","0","5","5","min","SCHEDULED"\r\n'
            '"M2","J1","0","5","5","min","SCHEDULED"\r\n'
        )
        parse_scheduling_csv(dup_csv)
    assert "duplicate job_id 'J1'" in str(exc_info.value)

    with pytest.raises(ProblemValidationError) as exc_info:
        # Duration mismatch in CSV
        dur_csv = (
            '"machine_id","job_id","start_time","completion_time","duration","time_unit","status"\r\n'
            '"M1","J1","0","5","99","min","SCHEDULED"\r\n'
        )
        parse_scheduling_csv(dur_csv)
    assert "duration mismatch" in str(exc_info.value)

    with pytest.raises(ProblemValidationError) as exc_info:
        # Machine overlap in CSV
        overlap_csv = (
            '"machine_id","job_id","start_time","completion_time","duration","time_unit","status"\r\n'
            '"M1","J1","0","10","10","min","SCHEDULED"\r\n'
            '"M1","J2","8","15","7","min","SCHEDULED"\r\n'
        )
        parse_scheduling_csv(overlap_csv)
    assert "Machine overlap detected in CSV" in str(exc_info.value)
