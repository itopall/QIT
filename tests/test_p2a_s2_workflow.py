"""Unit and integration tests for Milestone P2-A/S2 MVP API and CLI workflow.

Verifies:
1. Cross-format equivalence (CSV dir, CSV flags, XLSX, JSON, ZIP) -> identical canonical digest & CP-SAT solution.
2. CLI execution commands (solve-business and business-solve alias) across all input forms.
3. CLI exit codes (0 on success, 1 on CLI syntax error, 2 on validation/data error).
4. HTTP API endpoints (/v1/business/allocation/solve, /v1/business/solve, import, templates).
5. HTTP status codes (200, 400, 404, 413, 415, 422) with structured Turkish error reporting.
6. Security checks (Zip Slip, compression bomb limits, member count limits, path traversal).
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
import pytest
from starlette.testclient import TestClient

from qit_solver.api import app
from qit_solver.business.p2a_ingestion import (
    MAX_FILE_BYTES,
    P2AIngestionError,
    export_p2a_csv_bundle,
    export_p2a_xlsx_bytes,
    ingest_p2a,
)
from qit_solver.business.p2a_workflow import (
    SAMPLE_P2A_TEMPLATE,
    export_zip_csv_bundle,
    extract_zip_csv_bundle,
    format_business_solution,
    get_template_bytes,
    load_p2a_source_from_path,
    solve_p2a_business,
)
from qit_solver.exceptions import SolutionValidationError


@pytest.fixture(scope="module")
def sample_data():
    return {
        "resources": [
            {"resource_id": "res_1", "capacity": 10, "skills": "python, opt", "min_workload": 0, "max_workload": 10},
            {"resource_id": "res_2", "capacity": 10, "skills": "python", "min_workload": 0, "max_workload": 10},
        ],
        "tasks": [
            {"task_id": "task_1", "workload": 4, "required_skills": "opt", "allow_drop": True, "drop_penalty": 100.0, "eligible_resources": "res_1"},
            {"task_id": "task_2", "workload": 5, "required_skills": "python", "allow_drop": True, "drop_penalty": 100.0, "eligible_resources": "res_1, res_2"},
        ],
        "costs": [
            {"task_id": "task_1", "resource_id": "res_1", "cost": 15.0},
            {"task_id": "task_2", "resource_id": "res_1", "cost": 25.0},
            {"task_id": "task_2", "resource_id": "res_2", "cost": 20.0},
        ],
        "metadata": {
            "schema_version": "QITBusinessIngestionV1",
            "problem_id": "p2a-minimal-sample",
            "drop_enabled": True,
            "drop_option": "__drop__",
        },
    }


@pytest.fixture(scope="module")
def sample_artifacts_dir(sample_data, tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("p2a_s2_artifacts")
    csv_dir = tmp_dir / "csv_dir"
    csv_dir.mkdir()

    csv_bundle = export_p2a_csv_bundle(sample_data)
    for table, (fname, content) in csv_bundle.items():
        (csv_dir / fname).write_bytes(content)

    xlsx_path = tmp_dir / "sample.xlsx"
    xlsx_path.write_bytes(export_p2a_xlsx_bytes(sample_data))

    json_path = tmp_dir / "sample.json"
    json_path.write_text(json.dumps(sample_data, indent=2, ensure_ascii=False), encoding="utf-8")

    zip_path = tmp_dir / "sample.zip"
    zip_path.write_bytes(export_zip_csv_bundle(sample_data))

    return {
        "dir": tmp_dir,
        "csv_dir": csv_dir,
        "xlsx": xlsx_path,
        "json": json_path,
        "zip": zip_path,
        "csv_bundle": csv_bundle,
    }


@pytest.fixture(scope="module")
def api_client():
    return TestClient(app, base_url="http://localhost")


# ==============================================================================
# 1. Cross-Format Equivalence Tests
# ==============================================================================

def test_cross_format_equivalence(sample_artifacts_dir):
    """Ensure CSV dir, XLSX, JSON, and ZIP all yield identical canonical digest and CP-SAT solution."""
    csv_src = load_p2a_source_from_path(sample_artifacts_dir["csv_dir"])
    xlsx_src = load_p2a_source_from_path(sample_artifacts_dir["xlsx"])
    json_src = load_p2a_source_from_path(sample_artifacts_dir["json"])
    zip_src = load_p2a_source_from_path(sample_artifacts_dir["zip"])

    sources = [("CSV", csv_src), ("XLSX", xlsx_src), ("JSON", json_src), ("ZIP", zip_src)]
    results = []
    for name, src in sources:
        res = solve_p2a_business(src, solver_id="cp_sat")
        results.append(res)

    digests = [r["canonical_digest"] for r in results]
    assert len(set(digests)) == 1, f"Mismatched digests: {digests}"

    sha256s = [r["canonical_sha256"] for r in results]
    assert len(set(sha256s)) == 1, f"Mismatched sha256: {sha256s}"

    costs = [r["total_cost"] for r in results]
    assert len(set(costs)) == 1 and costs[0] == 35.0, f"Mismatched costs: {costs}"

    assignments = [json.dumps(r["assignment"], sort_keys=True) for r in results]
    assert len(set(assignments)) == 1, f"Mismatched assignments: {assignments}"
    assert results[0]["assignment"] == {"task_1": "res_1", "task_2": "res_2"}

    assert results[0]["dropped_tasks"] == []
    assert results[0]["resource_usage"] == {"res_1": 1, "res_2": 1}
    assert results[0]["resource_workload"] == {"res_1": 4, "res_2": 5}
    assert results[0]["is_feasible"] is True
    assert results[0]["validation_status"] == "VALID"
    assert results[0]["solver_status"] == "OPTIMAL"
    assert results[0]["solver_id"] == "cp_sat"


# ==============================================================================
# 2. CLI Execution & Option Tests
# ==============================================================================

def _run_cli(*args):
    cmd = [sys.executable, "-m", "qit_solver"] + list(args)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    return proc.returncode, proc.stdout, proc.stderr


def test_cli_solve_business_directory(sample_artifacts_dir):
    code, stdout, stderr = _run_cli("solve-business", str(sample_artifacts_dir["csv_dir"]))
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0
    assert data["solver_id"] == "cp_sat"


def test_cli_solve_business_xlsx(sample_artifacts_dir):
    code, stdout, stderr = _run_cli("solve-business", str(sample_artifacts_dir["xlsx"]))
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0


def test_cli_solve_business_json(sample_artifacts_dir):
    code, stdout, stderr = _run_cli("solve-business", str(sample_artifacts_dir["json"]))
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0


def test_cli_solve_business_zip(sample_artifacts_dir):
    code, stdout, stderr = _run_cli("solve-business", str(sample_artifacts_dir["zip"]))
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0


def test_cli_business_solve_alias(sample_artifacts_dir):
    code, stdout, stderr = _run_cli("business-solve", str(sample_artifacts_dir["zip"]))
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0


def test_cli_solve_business_flags(sample_artifacts_dir):
    csv_dir = sample_artifacts_dir["csv_dir"]
    code, stdout, stderr = _run_cli(
        "solve-business",
        "--resources", str(csv_dir / "resources.csv"),
        "--tasks", str(csv_dir / "tasks.csv"),
        "--costs", str(csv_dir / "costs.csv"),
        "--metadata", str(csv_dir / "metadata.csv"),
        "--solver", "cp_sat",
        "--cp-sat-time-limit", "5.0",
        "--cp-sat-workers", "1",
        "--cp-sat-seed", "12345",
    )
    assert code == 0, f"CLI error: {stderr}"
    data = json.loads(stdout)
    assert data["total_cost"] == 35.0


# ==============================================================================
# 3. CLI Error Handling & Exit Code Tests
# ==============================================================================

def test_cli_error_missing_all_arguments():
    code, stdout, stderr = _run_cli("solve-business")
    assert code == 1
    assert "Hata:" in stderr


def test_cli_error_conflicting_path_and_flags(sample_artifacts_dir):
    code, stdout, stderr = _run_cli(
        "solve-business",
        str(sample_artifacts_dir["zip"]),
        "--resources", str(sample_artifacts_dir["csv_dir"] / "resources.csv"),
    )
    assert code == 1
    assert "Hata: Hem input_path hem de açık CSV bayrakları" in stderr


def test_cli_error_partial_flags(sample_artifacts_dir):
    code, stdout, stderr = _run_cli(
        "solve-business",
        "--resources", str(sample_artifacts_dir["csv_dir"] / "resources.csv"),
    )
    assert code == 1
    assert "Hata: Açık CSV girişi için --resources, --tasks ve --costs bayraklarının tümü zorunludur." in stderr


def test_cli_error_file_not_found():
    code, stdout, stderr = _run_cli("solve-business", "nonexistent_p2a_data.zip")
    assert code == 2
    assert "Hata [FILE_NOT_FOUND]:" in stderr


def test_cli_error_single_csv_file(sample_artifacts_dir):
    code, stdout, stderr = _run_cli(
        "solve-business",
        str(sample_artifacts_dir["csv_dir"] / "resources.csv"),
    )
    assert code == 2
    assert "Hata [INVALID_IMPORT_SCHEMA]:" in stderr


def test_cli_error_validation_located(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text(json.dumps({
        "resources": [{"resource_id": "r1", "capacity": -1}],
        "tasks": [{"task_id": "t1"}],
        "costs": [{"task_id": "t1", "resource_id": "r1", "cost": 10.0}],
    }))
    code, stdout, stderr = _run_cli("solve-business", str(bad_json))
    assert code == 2
    assert "Hata [" in stderr
    assert "satır" in stderr or "dosya" in stderr


# ==============================================================================
# 4. HTTP API Endpoint Tests
# ==============================================================================

def test_api_template_endpoints(api_client):
    for kind in ("resources", "tasks", "costs", "metadata"):
        resp = api_client.get(f"/v1/business/allocation/template/{kind}")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]
        assert f"{kind}.csv" in resp.headers["content-disposition"]

    resp = api_client.get("/v1/business/allocation/template/excel")
    assert resp.status_code == 200
    assert "spreadsheetml.sheet" in resp.headers["content-type"]

    resp = api_client.get("/v1/business/allocation/template/zip")
    assert resp.status_code == 200
    assert "application/zip" in resp.headers["content-type"]

    resp = api_client.get("/v1/business/allocation/template/json")
    assert resp.status_code == 200
    assert "application/json" in resp.headers["content-type"]
    data = resp.json()
    assert set(data.keys()) >= {"resources", "tasks", "costs", "metadata"}

    resp = api_client.get("/v1/business/allocation/template/invalid_kind")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "INVALID_TEMPLATE"


def test_api_import_json(api_client, sample_data):
    resp = api_client.post("/v1/business/allocation/import", json=sample_data)
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    assert data["schema_version"] == "QITBusinessIngestionV1"
    assert "canonical_digest" in data
    assert data["counts"] == {"resources": 2, "tasks": 2, "costs": 3}


def test_api_import_alias(api_client, sample_data):
    resp = api_client.post("/v1/business/import", json=sample_data)
    assert resp.status_code == 200
    assert resp.json()["valid"] is True


def test_api_solve_json_direct(api_client, sample_data):
    resp = api_client.post("/v1/business/allocation/solve", json=sample_data)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_cost"] == 35.0
    assert data["assignment"] == {"task_1": "res_1", "task_2": "res_2"}
    assert data["is_feasible"] is True
    assert data["validation_status"] == "VALID"
    assert data["solver_id"] == "cp_sat"


def test_api_solve_json_wrapped(api_client, sample_data):
    body = {
        "data": sample_data,
        "solver": "cp_sat",
        "cp_sat": {"time_limit": 5.0, "num_workers": 1},
    }
    resp = api_client.post("/v1/business/allocation/solve", json=body)
    assert resp.status_code == 200
    assert resp.json()["total_cost"] == 35.0


def test_api_solve_alias(api_client, sample_data):
    resp = api_client.post("/v1/business/solve", json=sample_data)
    assert resp.status_code == 200
    assert resp.json()["total_cost"] == 35.0


def test_api_solve_multipart_csv_bundle(api_client, sample_artifacts_dir):
    bundle = sample_artifacts_dir["csv_bundle"]
    files = {
        "resources": (bundle["resources"][0], bundle["resources"][1], "text/csv"),
        "tasks": (bundle["tasks"][0], bundle["tasks"][1], "text/csv"),
        "costs": (bundle["costs"][0], bundle["costs"][1], "text/csv"),
        "metadata": (bundle["metadata"][0], bundle["metadata"][1], "text/csv"),
    }
    resp = api_client.post("/v1/business/allocation/solve", files=files, data={"solver": "cp_sat"})
    assert resp.status_code == 200
    assert resp.json()["total_cost"] == 35.0


def test_api_solve_multipart_xlsx(api_client, sample_artifacts_dir):
    content = sample_artifacts_dir["xlsx"].read_bytes()
    files = {"workbook": ("test.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 200
    assert resp.json()["total_cost"] == 35.0


def test_api_solve_multipart_zip(api_client, sample_artifacts_dir):
    content = sample_artifacts_dir["zip"].read_bytes()
    files = {"bundle": ("bundle.zip", content, "application/zip")}
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 200
    assert resp.json()["total_cost"] == 35.0


# ==============================================================================
# 5. HTTP API Error & Validation Tests
# ==============================================================================

def test_api_error_unsupported_media_type(api_client):
    resp = api_client.post(
        "/v1/business/allocation/solve",
        content=b"<xml></xml>",
        headers={"Content-Type": "application/xml"},
    )
    assert resp.status_code == 415


def test_api_error_malformed_json(api_client):
    resp = api_client.post(
        "/v1/business/allocation/solve",
        content=b"{bad-json",
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "MALFORMED_JSON"


def test_api_error_missing_csv_table_in_multipart(api_client, sample_artifacts_dir):
    bundle = sample_artifacts_dir["csv_bundle"]
    # Provide resources and tasks, omit costs
    files = {
        "resources": (bundle["resources"][0], bundle["resources"][1], "text/csv"),
        "tasks": (bundle["tasks"][0], bundle["tasks"][1], "text/csv"),
    }
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "MISSING_TABLE"


def test_api_error_located_validation_issue(api_client, sample_data):
    # Introduce negative cost
    bad = dict(sample_data)
    bad["costs"] = [
        {"task_id": "task_1", "resource_id": "res_1", "cost": -10.0},
    ]
    resp = api_client.post("/v1/business/allocation/solve", json=bad)
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "INVALID_NUMBER_FORMAT"
    issue = err["details"]["issue"]
    assert issue["field"] == "cost"
    assert issue["value_preview"] == "-10.0"


# ==============================================================================
# 6. Security, Limits, and Zip Slip Tests
# ==============================================================================

def test_zip_slip_rejection():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../etc/passwd", b"root:x:0:0:::")
        zf.writestr("resources.csv", b"resource_id,capacity\nr1,1\n")
        zf.writestr("tasks.csv", b"task_id\nt1\n")
        zf.writestr("costs.csv", b"task_id,resource_id,cost\nt1,r1,1\n")
    data = buf.getvalue()

    with pytest.raises(P2AIngestionError) as exc_info:
        extract_zip_csv_bundle(data)
    assert exc_info.value.code == "INVALID_ZIP_ARCHIVE"
    assert exc_info.value.status in (400, 422)


def test_zip_member_count_limit_rejection():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(130):
            zf.writestr(f"file_{i}.txt", b"x")
    data = buf.getvalue()

    with pytest.raises(P2AIngestionError) as exc_info:
        extract_zip_csv_bundle(data)
    assert exc_info.value.code == "IMPORT_SIZE_LIMIT"
    assert exc_info.value.status == 413


def test_zip_compression_bomb_ratio_rejection():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1 MB of repeated zeroes compresses to ~1 KB, ratio > 200
        zf.writestr("resources.csv", b"0" * (1024 * 1024))
        zf.writestr("tasks.csv", b"0" * (1024 * 1024))
        zf.writestr("costs.csv", b"0" * (1024 * 1024))
    data = buf.getvalue()

    with pytest.raises(P2AIngestionError) as exc_info:
        extract_zip_csv_bundle(data)
    assert exc_info.value.code in ("INVALID_ZIP_ARCHIVE", "IMPORT_SIZE_LIMIT")
    assert exc_info.value.status == 413


def test_corrupted_zip_archive():
    with pytest.raises(P2AIngestionError) as exc_info:
        extract_zip_csv_bundle(b"PK\x03\x04corrupted_header_data")
    assert exc_info.value.code == "INVALID_ZIP_ARCHIVE"
    assert exc_info.value.status == 400


# ==============================================================================
# 7. Result Integrity & Strict Verification Tests (Blocker 1 negative tests)
# ==============================================================================

def test_format_solution_rejects_missing_solver(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_status": "OPTIMAL",
        "validation_status": "VALID",
        "is_feasible": True,
        "objective_value": 35.0,
        "recalculated_objective": 35.0,
        "assignment": {"task_1": "res_1", "task_2": "res_2"},
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "solver_id" in str(exc.value)


def test_format_solution_rejects_solver_mismatch(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "classical_heuristic",
        "solver_status": "FEASIBLE",
        "validation_status": "VALID",
        "is_feasible": True,
        "objective_value": 35.0,
        "recalculated_objective": 35.0,
        "assignment": {"task_1": "res_1", "task_2": "res_2"},
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data, requested_solver="cp_sat")
    assert "Çözücü uyumsuzluğu" in str(exc.value)


def test_format_solution_rejects_invalid_validation_status(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "cp_sat",
        "solver_status": "OPTIMAL",
        "validation_status": "INVALID",
        "is_feasible": True,
        "objective_value": 35.0,
        "recalculated_objective": 35.0,
        "assignment": {"task_1": "res_1", "task_2": "res_2"},
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "validation_status='INVALID'" in str(exc.value)


def test_format_solution_rejects_non_feasible(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "cp_sat",
        "solver_status": "INFEASIBLE",
        "validation_status": "VALID",
        "is_feasible": False,
        "objective_value": None,
        "assignment": {},
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "uygulanabilir" in str(exc.value)


def test_format_solution_rejects_missing_objective(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "cp_sat",
        "solver_status": "OPTIMAL",
        "validation_status": "VALID",
        "is_feasible": True,
        "assignment": {"task_1": "res_1", "task_2": "res_2"},
    }
    # Notice: no objective_value or recalculated_objective (must not fallback to 0.0)
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "maliyet" in str(exc.value)


def test_format_solution_rejects_empty_assignment_when_tasks_exist(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "cp_sat",
        "solver_status": "OPTIMAL",
        "validation_status": "VALID",
        "is_feasible": True,
        "objective_value": 35.0,
        "recalculated_objective": 35.0,
        "assignment": {},
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "atama (assignment) boş döndü" in str(exc.value)


def test_format_solution_rejects_incomplete_assignment(sample_data):
    ingestion_res = ingest_p2a(sample_data)
    problem = ingestion_res.canonical_problem
    raw_solver_data = {
        "solver_id": "cp_sat",
        "solver_status": "OPTIMAL",
        "validation_status": "VALID",
        "is_feasible": True,
        "objective_value": 35.0,
        "recalculated_objective": 35.0,
        "assignment": {"task_1": "res_1"},  # task_2 is missing
    }
    with pytest.raises(SolutionValidationError) as exc:
        format_business_solution(problem, ingestion_res, raw_solver_data)
    assert "eksik görevler" in str(exc.value)


# ==============================================================================
# 8. HTTP Isolation & Multipart Fail-Closed Tests (Blocker 2 & Extra controls)
# ==============================================================================

def test_api_rejects_unexpected_form_fields(api_client, sample_artifacts_dir):
    bundle = sample_artifacts_dir["csv_bundle"]
    files = {
        "resources": (bundle["resources"][0], bundle["resources"][1], "text/csv"),
        "tasks": (bundle["tasks"][0], bundle["tasks"][1], "text/csv"),
        "costs": (bundle["costs"][0], bundle["costs"][1], "text/csv"),
        "metadata": (bundle["metadata"][0], bundle["metadata"][1], "text/csv"),
        "unauthorized_payload": ("payload.exe", b"malicious", "application/octet-stream"),
    }
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_IMPORT"
    assert "unauthorized_payload" in resp.json()["error"]["message"]


def test_api_rejects_invalid_single_file_field_name(api_client, sample_artifacts_dir):
    content = sample_artifacts_dir["xlsx"].read_bytes()
    files = {"custom_field": ("minimal.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_IMPORT"
    assert "custom_field" in resp.json()["error"]["message"]


def test_api_rejects_unsupported_single_file_extension(api_client):
    files = {"file": ("script.py", b"print('hello')", "text/x-python")}
    resp = api_client.post("/v1/business/allocation/solve", files=files)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_IMPORT"
    assert "script.py" in resp.json()["error"]["message"]


def test_api_rejects_json_conflicting_inputs(api_client, sample_data):
    body = {
        "data": sample_data,
        "resources": sample_data["resources"],
    }
    resp = api_client.post("/v1/business/allocation/solve", json=body)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "CONFLICTING_INPUTS"


def test_api_rejects_unexpected_json_root_keys(api_client, sample_data):
    body = dict(sample_data)
    body["malicious_flag"] = True
    resp = api_client.post("/v1/business/allocation/solve", json=body)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_IMPORT_SCHEMA"
