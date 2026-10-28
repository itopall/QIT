"""Milestone P2-A (TASK_OPT_22A-S1): Core CSV/XLSX/JSON ingestion and security tests.

Verifies the QITBusinessIngestionV1 contract:
- 6 deterministic JSON/CSV/XLSX equivalence vectors with pinned `QIT_BIZ_V1:` SHA-256 digests
- Canonical `ResourceAllocationProblem` and `to_dict()` preservation + CP-SAT proof parity
- 30+ negative, security, limit, numeric, FK, DROP, workload, header, and source-location tests
- Isolated subprocess execution guard (`ingest_p2a_isolated`)
"""

from __future__ import annotations

import asyncio
import copy
import csv
import hashlib
import io
import json
import os
import stat
import sys
from typing import Any
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from openpyxl import Workbook, load_workbook
import pytest

from qit_solver.business.p2a_ingestion import (
    DEFAULT_PROBLEM_ID,
    HASH_DOMAIN_BYTES,
    HASH_DOMAIN_PREFIX,
    IngestionBudget,
    MAX_CELL_LENGTH,
    MAX_COST_ROWS,
    MAX_FILE_BYTES,
    MAX_RESOURCES,
    MAX_TASKS,
    MAX_UNCOMPRESSED_XLSX_BYTES,
    MAX_VALUE_PREVIEW_LENGTH,
    P2AIngestionError,
    SCHEMA_VERSION,
    canonical_digest,
    canonical_hash_preimage,
    canonical_payload_bytes,
    canonical_sha256_hex,
    export_p2a_csv_bundle,
    export_p2a_xlsx_bytes,
    ingest_p2a,
    ingest_p2a_csv,
    ingest_p2a_isolated,
    ingest_p2a_json,
    ingest_p2a_xlsx,
)
from qit_solver.constants import CP_SAT_SOLVER_ID
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


# ============================================================================
# 1. DETERMINISTIC EQUIVALENCE VECTORS (JSON / CSV / XLSX) & PINNED DIGESTS
# ============================================================================

EQUIVALENCE_VECTORS: dict[str, dict[str, Any]] = {
    "V01_MINIMAL_DEFAULTS": {
        "payload": {
            "resources": [
                {"resource_id": "R1", "capacity": 2},
                {"resource_id": "R2", "capacity": 1},
            ],
            "tasks": [
                {"task_id": "T1", "drop_penalty": 50},
                {"task_id": "T2", "drop_penalty": 50},
            ],
            "costs": [
                {"task_id": "T1", "resource_id": "R1", "cost": 10},
                {"task_id": "T1", "resource_id": "R2", "cost": 20},
                {"task_id": "T2", "resource_id": "R1", "cost": 15},
                {"task_id": "T2", "resource_id": "R2", "cost": 5},
            ],
        },
        "expected_canonical": {
            "problem_id": DEFAULT_PROBLEM_ID,
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T1", "T2"],
            "resources": ["R1", "R2"],
            "capacities": {"R1": 2, "R2": 1},
            "cost_matrix": {
                "T1": {"R1": 10.0, "R2": 20.0},
                "T2": {"R1": 15.0, "R2": 5.0},
            },
            "drop_enabled": True,
            "drop_option": "DROP",
            "drop_penalties": {"T1": 50.0, "T2": 50.0},
            "task_eligibility": {
                "T1": ["R1", "R2", "DROP"],
                "T2": ["R1", "R2", "DROP"],
            },
        },
    },
    "V02_SKILLS_AND_MIXED_ALLOW_DROP": {
        "payload": {
            "metadata": {
                "schema_version": "QITBusinessIngestionV1",
                "problem_id": "vec02_skills_drop",
                "drop_enabled": True,
                "drop_option": "DROP",
            },
            "resources": [
                {"resource_id": "R1", "capacity": 1, "skills": "python, ml"},
                {"resource_id": "R2", "capacity": 2, "skills": "python, sql, cloud"},
            ],
            "tasks": [
                {
                    "task_id": "T1",
                    "required_skills": "python, ml",
                    "allow_drop": True,
                    "drop_penalty": 100.5,
                },
                {
                    "task_id": "T2",
                    "required_skills": "sql",
                    "allow_drop": False,
                    "drop_penalty": None,
                },
                {
                    "task_id": "T3",
                    "required_skills": "rust",
                    "allow_drop": True,
                    "drop_penalty": 45.25,
                },
            ],
            "costs": [
                {"task_id": "T1", "resource_id": "R1", "cost": 12.5},
                {"task_id": "T1", "resource_id": "R2", "cost": 18.0},
                {"task_id": "T2", "resource_id": "R1", "cost": 30.0},
                {"task_id": "T2", "resource_id": "R2", "cost": 14.75},
                {"task_id": "T3", "resource_id": "R1", "cost": 22.0},
                {"task_id": "T3", "resource_id": "R2", "cost": 25.0},
            ],
        },
        "expected_canonical": {
            "problem_id": "vec02_skills_drop",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T1", "T2", "T3"],
            "resources": ["R1", "R2"],
            "capacities": {"R1": 1, "R2": 2},
            "cost_matrix": {
                "T1": {"R1": 12.5, "R2": 18.0},
                "T2": {"R1": 30.0, "R2": 14.75},
                "T3": {"R1": 22.0, "R2": 25.0},
            },
            "drop_enabled": True,
            "drop_option": "DROP",
            "drop_penalties": {"T1": 100.5, "T3": 45.25},
            "task_eligibility": {
                "T1": ["R1", "R2", "DROP"],
                "T2": ["R1", "R2"],
                "T3": ["R1", "R2", "DROP"],
            },
            "required_skills": {
                "T1": ["python", "ml"],
                "T2": ["sql"],
                "T3": ["rust"],
            },
            "available_skills": {
                "R1": ["python", "ml"],
                "R2": ["python", "sql", "cloud"],
            },
        },
    },
    "V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP": {
        "payload": {
            "metadata": {
                "schema_version": "1",
                "problem_id": "vec03_workload_bounds",
                "drop_enabled": True,
                "drop_option": "UNASSIGNED",
            },
            "resources": [
                {"resource_id": "W1", "capacity": 3, "min_workload": 2, "max_workload": 6},
                {"resource_id": "W2", "capacity": 2, "min_workload": 0, "max_workload": 5},
            ],
            "tasks": [
                {
                    "task_id": "J1",
                    "workload": 2,
                    "allow_drop": False,
                    "drop_penalty": None,
                    "eligible_resources": "W2, W1",
                },
                {
                    "task_id": "J2",
                    "workload": 3,
                    "allow_drop": True,
                    "drop_penalty": 200,
                    "eligible_resources": "W1",
                },
                {
                    "task_id": "J3",
                    "workload": 4,
                    "allow_drop": True,
                    "drop_penalty": 150.125,
                    "eligible_resources": "W2",
                },
            ],
            "costs": [
                {"task_id": "J1", "resource_id": "W1", "cost": 10},
                {"task_id": "J1", "resource_id": "W2", "cost": 12},
                {"task_id": "J2", "resource_id": "W1", "cost": 20},
                {"task_id": "J3", "resource_id": "W2", "cost": 15},
            ],
        },
        "expected_canonical": {
            "problem_id": "vec03_workload_bounds",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["J1", "J2", "J3"],
            "resources": ["W1", "W2"],
            "capacities": {"W1": 3, "W2": 2},
            "cost_matrix": {
                "J1": {"W1": 10.0, "W2": 12.0},
                "J2": {"W1": 20.0},
                "J3": {"W2": 15.0},
            },
            "drop_enabled": True,
            "drop_option": "UNASSIGNED",
            "drop_penalties": {"J2": 200.0, "J3": 150.125},
            "task_eligibility": {
                "J1": ["W1", "W2"],
                "J2": ["W1", "UNASSIGNED"],
                "J3": ["W2", "UNASSIGNED"],
            },
            "task_workload": {"J1": 2, "J2": 3, "J3": 4},
            "min_workload": {"W1": 2, "W2": 0},
            "max_workload": {"W1": 6, "W2": 5},
        },
    },
    "V04_DROP_DISABLED_TURKISH_SYNONYMS_8_DECIMALS": {
        "payload": {
            "metadata": {
                "şema_sürümü": "v1",
                "problem_kimliği": "vec04_no_drop_tr",
                "drop_aktif": False,
                "drop_seçeneği": "BIRAK",
            },
            "resources": [
                {"kaynak_id": "Ahmet", "kapasite": 2, "yetkinlikler": "Montaj, Kalite", "min_iş_yükü": 1, "max_iş_yükü": 5},
                {"kaynak_id": "Ayşe", "kapasite": 2, "yetkinlikler": "Paketleme, Kalite", "min_iş_yükü": 1, "max_iş_yükü": 5},
            ],
            "tasks": [
                {"görev_id": "G1", "iş_yükü": 2, "gerekli_yetkinlikler": "Montaj", "bırakılabilir": False},
                {"görev_id": "G2", "iş_yükü": 2, "gerekli_yetkinlikler": "Kalite", "bırakılabilir": False},
            ],
            "costs": [
                {"görev_id": "G1", "kaynak_id": "Ahmet", "maliyet": "12.12345678"},
                {"görev_id": "G1", "kaynak_id": "Ayşe", "maliyet": "40.5"},
                {"görev_id": "G2", "kaynak_id": "Ahmet", "maliyet": "18.87654321"},
                {"görev_id": "G2", "kaynak_id": "Ayşe", "maliyet": "11.25"},
            ],
        },
        "expected_canonical": {
            "problem_id": "vec04_no_drop_tr",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["G1", "G2"],
            "resources": ["Ahmet", "Ayşe"],
            "capacities": {"Ahmet": 2, "Ayşe": 2},
            "cost_matrix": {
                "G1": {"Ahmet": 12.12345678, "Ayşe": 40.5},
                "G2": {"Ahmet": 18.87654321, "Ayşe": 11.25},
            },
            "drop_enabled": False,
            "drop_option": "BIRAK",
            "task_eligibility": {
                "G1": ["Ahmet", "Ayşe"],
                "G2": ["Ahmet", "Ayşe"],
            },
            "required_skills": {"G1": ["Montaj"], "G2": ["Kalite"]},
            "available_skills": {
                "Ahmet": ["Montaj", "Kalite"],
                "Ayşe": ["Paketleme", "Kalite"],
            },
            "task_workload": {"G1": 2, "G2": 2},
            "min_workload": {"Ahmet": 1, "Ayşe": 1},
            "max_workload": {"Ahmet": 5, "Ayşe": 5},
        },
    },
    "V05_UNICODE_NFKC_AND_WHITESPACE_NORMALIZATION": {
        "payload": {
            "metadata": {
                "problem_id": "  vec05_\uff55nicode  ",
                "drop_enabled": True,
            },
            "resources": [
                {"resource_id": "  \uff32\uff11  ", "capacity": 1, "skills": "  Veri   Analizi ,  \uff30ython "},
                {"resource_id": "R2", "capacity": 1, "skills": "SQL"},
            ],
            "tasks": [
                {
                    "task_id": " \uff34\uff11 ",
                    "workload": 1,
                    "required_skills": "Veri Analizi, Python",
                    "allow_drop": True,
                    "drop_penalty": 50,
                    "eligible_resources": " R1 , R2 ",
                },
            ],
            "costs": [
                {"task_id": "T1", "resource_id": "R1", "cost": 7.5},
                {"task_id": " \uff34\uff11 ", "resource_id": " R2 ", "cost": 9.0},
            ],
        },
        "expected_canonical": {
            "problem_id": "vec05_unicode",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T1"],
            "resources": ["R1", "R2"],
            "capacities": {"R1": 1, "R2": 1},
            "cost_matrix": {"T1": {"R1": 7.5, "R2": 9.0}},
            "drop_enabled": True,
            "drop_option": "DROP",
            "drop_penalties": {"T1": 50.0},
            "task_eligibility": {"T1": ["R1", "R2", "DROP"]},
            "required_skills": {"T1": ["Veri Analizi", "Python"]},
            "available_skills": {"R1": ["Veri Analizi", "Python"], "R2": ["SQL"]},
            "task_workload": {"T1": 1},
        },
    },
    "V06_MANDATORY_TASKS_ALLOW_DROP_FALSE": {
        "payload": {
            "resources": [
                {"resource_id": "R1", "capacity": 2},
                {"resource_id": "R2", "capacity": 1},
            ],
            "tasks": [
                {"task_id": "T1", "allow_drop": False},
                {"task_id": "T2", "allow_drop": False},
            ],
            "costs": [
                {"task_id": "T1", "resource_id": "R1", "cost": 10},
                {"task_id": "T1", "resource_id": "R2", "cost": 20},
                {"task_id": "T2", "resource_id": "R1", "cost": 15},
                {"task_id": "T2", "resource_id": "R2", "cost": 5},
            ],
        },
        "expected_canonical": {
            "problem_id": DEFAULT_PROBLEM_ID,
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T1", "T2"],
            "resources": ["R1", "R2"],
            "capacities": {"R1": 2, "R2": 1},
            "cost_matrix": {
                "T1": {"R1": 10.0, "R2": 20.0},
                "T2": {"R1": 15.0, "R2": 5.0},
            },
            "drop_enabled": True,
            "drop_option": "DROP",
            "task_eligibility": {
                "T1": ["R1", "R2"],
                "T2": ["R1", "R2"],
            },
        },
    },
}

PINNED_DIGESTS: dict[str, str] = {
    # V01: Omitted allow_drop under default drop_enabled=True resolves to effective_allow_drop=True
    # and requires explicit drop_penalty (50.0), appending DROP to task_eligibility.
    "V01_MINIMAL_DEFAULTS": (
        "QIT_BIZ_V1:5eb375120a0f5574664625c33f36c682f0042a7f70f998cf545d83d7c732141b"
    ),
    "V02_SKILLS_AND_MIXED_ALLOW_DROP": (
        "QIT_BIZ_V1:21f67457fe2a44854ef35289e9ebb75b5b31da1a178f098546133a249121e67b"
    ),
    "V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP": (
        "QIT_BIZ_V1:bf763401140379a703d972584f7a9a6fe96341eb3b1a62069a784ebf37f2ac8e"
    ),
    "V04_DROP_DISABLED_TURKISH_SYNONYMS_8_DECIMALS": (
        "QIT_BIZ_V1:43abfd7bbbef7da12287f49f5c954590a920de603cf596ec3e8629bc4f9464ec"
    ),
    "V05_UNICODE_NFKC_AND_WHITESPACE_NORMALIZATION": (
        "QIT_BIZ_V1:a1b98fd13cab2382b4ab1543eac106fe3863350792a853f5acefcdf2c3f216e8"
    ),
    # V06: Explicit allow_drop=False under default drop_enabled=True keeps tasks mandatory without DROP.
    "V06_MANDATORY_TASKS_ALLOW_DROP_FALSE": (
        "QIT_BIZ_V1:4b509502dcd746acf64ec0f338cf4515637207da2c2c71440698de6a3fe2eab1"
    ),
}


@pytest.mark.parametrize("vec_name", list(EQUIVALENCE_VECTORS))
def test_equivalence_vectors_json_csv_xlsx_and_pinned_digest(vec_name: str):
    spec = EQUIVALENCE_VECTORS[vec_name]
    payload = spec["payload"]
    expected_canonical = spec["expected_canonical"]

    # 1. Ingest via JSON (both dict and serialized JSON string)
    res_dict = ingest_p2a(copy.deepcopy(payload))
    res_json = ingest_p2a_json(json.dumps(payload, ensure_ascii=False))

    # 2. Ingest via CSV bundle
    csv_bundle = export_p2a_csv_bundle(payload)
    res_csv = ingest_p2a_csv(csv_bundle)

    # 3. Ingest via XLSX workbook
    xlsx_data = export_p2a_xlsx_bytes(payload)
    res_xlsx = ingest_p2a_xlsx(("vector.xlsx", xlsx_data))

    # Verify canonical model and to_dict() equality across all 4 representations
    assert res_dict.valid and res_json.valid and res_csv.valid and res_xlsx.valid
    assert res_dict.schema_version == SCHEMA_VERSION
    assert res_dict.canonical_problem.to_dict() == expected_canonical
    assert res_json.canonical_problem == res_dict.canonical_problem
    assert res_csv.canonical_problem == res_dict.canonical_problem
    assert res_xlsx.canonical_problem == res_dict.canonical_problem

    # Verify byte-for-byte canonical payload & domain-separated preimage
    expected_bytes = json.dumps(
        expected_canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    assert canonical_payload_bytes(res_csv.canonical_problem) == expected_bytes
    assert canonical_payload_bytes(res_xlsx.canonical_problem) == expected_bytes
    assert canonical_hash_preimage(res_csv.canonical_problem) == HASH_DOMAIN_BYTES + expected_bytes

    expected_sha256 = hashlib.sha256(HASH_DOMAIN_BYTES + expected_bytes).hexdigest()
    expected_digest = f"{HASH_DOMAIN_PREFIX}{expected_sha256}"
    assert expected_digest == PINNED_DIGESTS[vec_name]

    for res in (res_dict, res_json, res_csv, res_xlsx):
        assert res.canonical_sha256 == expected_sha256
        assert res.canonical_digest == expected_digest
        assert res.hash_domain == HASH_DOMAIN_PREFIX
        assert canonical_digest(res.canonical_problem) == expected_digest
        assert canonical_sha256_hex(res.canonical_problem) == expected_sha256
        # Verify round-trip reconstruction through parse_problem_dict
        rebuilt = parse_problem_dict(res.canonical_problem.to_dict())
        assert rebuilt == res.canonical_problem


def test_cp_sat_solving_and_p1_optimality_proof_preservation():
    """Verify ingested models solve identically in CP-SAT and preserve P1 proof minting."""
    for vec_name in ("V02_SKILLS_AND_MIXED_ALLOW_DROP", "V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP", "V04_DROP_DISABLED_TURKISH_SYNONYMS_8_DECIMALS"):
        payload = EQUIVALENCE_VECTORS[vec_name]["payload"]
        prob_csv = ingest_p2a_csv(export_p2a_csv_bundle(payload)).canonical_problem
        prob_xlsx = ingest_p2a_xlsx(export_p2a_xlsx_bytes(payload)).canonical_problem

        sol_csv = solve(prob_csv, solver_id=CP_SAT_SOLVER_ID)
        sol_xlsx = solve(prob_xlsx, solver_id=CP_SAT_SOLVER_ID)

        assert sol_csv.validation_status == "VALID"
        assert sol_xlsx.validation_status == "VALID"
        assert sol_csv.solver_status == "OPTIMAL"
        assert sol_csv.assignment == sol_xlsx.assignment
        assert sol_csv.recalculated_objective == sol_xlsx.recalculated_objective

        rep_csv = validate_candidate_solution(
            prob_csv,
            CandidateAssignment(
                assignment=sol_csv.assignment,
                solver_reported_objective=sol_csv.solver_reported_objective,
            ),
        )
        assert rep_csv.is_feasible is True
        assert proof_status(prob_csv, sol_csv, rep_csv) == PROVEN_OPTIMAL
        assert optimality_scope(prob_csv) == optimality_scope(prob_xlsx)


# ============================================================================
# 2. NEGATIVE, SECURITY, LIMIT, AND SOURCE-LOCATION DIAGNOSTIC TESTS
# ============================================================================

def _base_valid_payload() -> dict[str, Any]:
    return copy.deepcopy(EQUIVALENCE_VECTORS["V02_SKILLS_AND_MIXED_ALLOW_DROP"]["payload"])


def _assert_issue_contract(
    exc_info: pytest.ExceptionInfo[P2AIngestionError],
    *,
    expected_code: str,
    expected_file: str | None = None,
    expected_sheet: str | None = None,
    expected_row: int | None = None,
    expected_column: str | None = None,
    expected_cell: str | None = None,
    expected_field: str | None = None,
) -> dict[str, Any]:
    err = exc_info.value
    issue = err.issue
    assert set(issue.keys()) == {
        "code",
        "file",
        "sheet",
        "row",
        "column",
        "cell",
        "field",
        "value_preview",
        "message",
    }
    assert err.code == expected_code
    assert issue["code"] == expected_code
    if expected_file is not None:
        assert issue["file"] == expected_file
    if expected_sheet is not None:
        assert issue["sheet"] == expected_sheet
    if expected_row is not None:
        assert issue["row"] == expected_row
    if expected_column is not None:
        assert issue["column"] == expected_column
    if expected_cell is not None:
        assert issue["cell"] == expected_cell
    if expected_field is not None:
        assert issue["field"] == expected_field
    if issue["value_preview"] is not None:
        assert len(issue["value_preview"]) <= MAX_VALUE_PREVIEW_LENGTH
    assert isinstance(issue["message"], str) and issue["message"]
    return issue


def _csv_from_rows(rows: list[list[Any]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


# --- N01-N04: Header errors ---

def test_n01_unknown_header_rejected_with_location():
    files = export_p2a_csv_bundle(_base_valid_payload())
    files["resources"] = ("resources.csv", _csv_from_rows([
        ["resource_id", "capacity", "unknown_fuzzy_col"],
        ["R1", "2", "foo"],
    ]))
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc,
        expected_code="UNKNOWN_HEADER",
        expected_file="resources.csv",
        expected_sheet="resources",
        expected_row=1,
        expected_column="unknown_fuzzy_col",
        expected_cell="C1",
    )


def test_n02_duplicate_synonym_header_rejected():
    files = export_p2a_csv_bundle(_base_valid_payload())
    files["tasks"] = ("tasks.csv", _csv_from_rows([
        ["task_id", "job_id", "workload"],
        ["T1", "T1", "1"],
    ]))
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc,
        expected_code="DUPLICATE_HEADER",
        expected_file="tasks.csv",
        expected_sheet="tasks",
        expected_row=1,
        expected_column="job_id",
        expected_cell="B1",
        expected_field="task_id",
    )


def test_n03_missing_required_header_rejected():
    files = export_p2a_csv_bundle(_base_valid_payload())
    files["resources"] = ("resources.csv", _csv_from_rows([
        ["resource_id", "skills"],
        ["R1", "python"],
    ]))
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc,
        expected_code="MISSING_REQUIRED_HEADER",
        expected_file="resources.csv",
        expected_sheet="resources",
        expected_row=1,
        expected_field="capacity",
    )


def test_n04_empty_header_cell_rejected():
    files = export_p2a_csv_bundle(_base_valid_payload())
    files["costs"] = ("costs.csv", _csv_from_rows([
        ["task_id", "", "cost"],
        ["T1", "R1", "10"],
    ]))
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc,
        expected_code="INVALID_HEADER",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=1,
        expected_cell="B1",
    )


# --- N05-N09: ID & skill collisions ---

def test_n05_resource_id_casefold_collision():
    payload = _base_valid_payload()
    payload["resources"].append({"resource_id": "r1", "capacity": 1, "skills": "python"})
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_file="resources.csv",
        expected_sheet="resources",
        expected_row=4,
        expected_column="resource_id",
        expected_cell="A4",
        expected_field="resource_id",
    )


def test_n06_task_id_nfkc_collision():
    payload = _base_valid_payload()
    payload["tasks"].append({
        "task_id": "\uff34\uff11",  # Fullwidth 'T1'
        "required_skills": "",
        "allow_drop": False,
        "drop_penalty": None,
    })
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(export_p2a_xlsx_bytes(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_file="workbook.xlsx",
        expected_sheet="tasks",
        expected_row=5,
        expected_column="task_id",
        expected_cell="A5",
        expected_field="task_id",
    )


def test_n07_resource_id_collides_with_drop_option():
    payload = _base_valid_payload()
    payload["resources"][0]["resource_id"] = "drop"
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_sheet="resources",
        expected_row=2,
        expected_field="resource_id",
    )


def test_n08_intra_row_duplicate_skill_casefold_collision():
    payload = _base_valid_payload()
    payload["resources"][0]["skills"] = "Python, ml, python"
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_sheet="resources",
        expected_row=2,
        expected_column="skills",
        expected_cell="C2",
        expected_field="skills",
    )


def test_n09_cross_table_skill_case_collision():
    payload = _base_valid_payload()
    payload["tasks"][0]["required_skills"] = "Python, ml"  # 'Python' vs 'python' in resources
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="required_skills",
        expected_field="required_skills",
    )


# --- N10-N16: Foreign keys, duplicate costs, missing/ineligible costs ---

def test_n10_unknown_task_fk_in_costs():
    payload = _base_valid_payload()
    payload["costs"].append({"task_id": "T_UNKNOWN", "resource_id": "R1", "cost": 10.0})
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="UNKNOWN_FOREIGN_KEY",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=8,
        expected_column="task_id",
        expected_cell="A8",
        expected_field="task_id",
    )


def test_n11_unknown_resource_fk_in_costs():
    payload = _base_valid_payload()
    payload["costs"].append({"task_id": "T1", "resource_id": "R_GHOST", "cost": 10.0})
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="UNKNOWN_FOREIGN_KEY",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=8,
        expected_column="resource_id",
        expected_cell="B8",
        expected_field="resource_id",
    )


def test_n12_case_mismatched_fk_in_costs_rejected():
    payload = _base_valid_payload()
    payload["costs"][0]["resource_id"] = "r1"  # Canonical is 'R1'
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="ID_COLLISION",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=2,
        expected_column="resource_id",
        expected_cell="B2",
        expected_field="resource_id",
    )


def test_n13_unknown_resource_in_eligible_resources():
    payload = _base_valid_payload()
    payload["tasks"][0]["eligible_resources"] = "R1, R999"
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="UNKNOWN_FOREIGN_KEY",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="eligible_resources",
        expected_field="eligible_resources",
    )


def test_n14_duplicate_cost_entry_rejected():
    payload = _base_valid_payload()
    payload["costs"].append({"task_id": "T1", "resource_id": "R1", "cost": 99.0})
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(export_p2a_xlsx_bytes(payload))
    _assert_issue_contract(
        exc,
        expected_code="DUPLICATE_COST_ENTRY",
        expected_file="workbook.xlsx",
        expected_sheet="costs",
        expected_row=8,
        expected_column="resource_id",
        expected_cell="B8",
        expected_field="resource_id",
    )


def test_n15_missing_cost_entry_for_eligible_resource():
    payload = _base_valid_payload()
    payload["costs"].pop()  # Removes (T3, R2)
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="MISSING_COST_ENTRY",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_field="cost",
    )


def test_n16_ineligible_cost_entry_rejected():
    payload = copy.deepcopy(EQUIVALENCE_VECTORS["V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP"]["payload"])
    # J2 is only eligible for W1; adding cost for (J2, W2) must fail closed
    payload["costs"].append({"task_id": "J2", "resource_id": "W2", "cost": 50})
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="INELIGIBLE_COST_ENTRY",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=6,
        expected_field="resource_id",
    )


# --- N17-N22: DROP policy violations ---

def test_n17_drop_disabled_with_task_allow_drop_true():
    payload = _base_valid_payload()
    payload["metadata"]["drop_enabled"] = False
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="allow_drop",
        expected_field="allow_drop",
    )


def test_n18_drop_disabled_with_drop_penalty_present():
    payload = _base_valid_payload()
    payload["metadata"]["drop_enabled"] = False
    for t in payload["tasks"]:
        t["allow_drop"] = None
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="drop_penalty",
        expected_field="drop_penalty",
    )


def test_n19_allow_drop_false_with_drop_penalty_rejected():
    payload = _base_valid_payload()
    payload["tasks"][1]["allow_drop"] = False
    payload["tasks"][1]["drop_penalty"] = 50.0
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="tasks",
        expected_row=3,
        expected_column="drop_penalty",
        expected_field="drop_penalty",
    )


def test_n20_allow_drop_true_missing_drop_penalty_rejected():
    payload = _base_valid_payload()
    payload["tasks"][0]["allow_drop"] = True
    payload["tasks"][0]["drop_penalty"] = None
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="drop_penalty",
        expected_field="drop_penalty",
    )


def _build_drop_policy_payload(
    *,
    drop_enabled: bool,
    allow_drop_state: str,  # "omitted", "empty", "true", "false"
    drop_penalty_state: str,  # "omitted", "empty", "present"
) -> dict[str, Any]:
    task_row: dict[str, Any] = {"task_id": "T1"}
    if allow_drop_state == "empty":
        task_row["allow_drop"] = None
    elif allow_drop_state == "true":
        task_row["allow_drop"] = True
    elif allow_drop_state == "false":
        task_row["allow_drop"] = False

    if drop_penalty_state == "empty":
        task_row["drop_penalty"] = None
    elif drop_penalty_state == "present":
        task_row["drop_penalty"] = 75.5

    return {
        "metadata": {
            "schema_version": "QITBusinessIngestionV1",
            "problem_id": "drop_matrix_test",
            "drop_enabled": drop_enabled,
        },
        "resources": [
            {"resource_id": "R1", "capacity": 1},
            {"resource_id": "R2", "capacity": 1},
        ],
        "tasks": [task_row],
        "costs": [
            {"task_id": "T1", "resource_id": "R1", "cost": 10.0},
            {"task_id": "T1", "resource_id": "R2", "cost": 20.0},
        ],
    }


def _ingest_in_format(payload: dict[str, Any], fmt: str):
    if fmt == "csv":
        return ingest_p2a_csv(export_p2a_csv_bundle(payload))
    if fmt == "xlsx":
        return ingest_p2a_xlsx(("matrix.xlsx", export_p2a_xlsx_bytes(payload)))
    if fmt == "json":
        return ingest_p2a_json(json.dumps(payload), filename="matrix.json")
    raise ValueError(fmt)


@pytest.mark.parametrize("fmt", ["csv", "xlsx", "json"])
@pytest.mark.parametrize(
    ("drop_enabled", "allow_drop_state", "drop_penalty_state", "expected_eligibility", "expected_penalties"),
    [
        (True, "omitted", "present", ["R1", "R2", "DROP"], {"T1": 75.5}),
        (True, "empty", "present", ["R1", "R2", "DROP"], {"T1": 75.5}),
        (True, "true", "present", ["R1", "R2", "DROP"], {"T1": 75.5}),
        (True, "false", "omitted", ["R1", "R2"], None),
        (True, "false", "empty", ["R1", "R2"], None),
        (False, "omitted", "omitted", ["R1", "R2"], None),
        (False, "empty", "empty", ["R1", "R2"], None),
        (False, "false", "omitted", ["R1", "R2"], None),
        (False, "false", "empty", ["R1", "R2"], None),
    ],
)
def test_n20b_drop_policy_valid_matrix_csv_xlsx_json(
    fmt: str,
    drop_enabled: bool,
    allow_drop_state: str,
    drop_penalty_state: str,
    expected_eligibility: list[str],
    expected_penalties: dict[str, float] | None,
):
    payload = _build_drop_policy_payload(
        drop_enabled=drop_enabled,
        allow_drop_state=allow_drop_state,
        drop_penalty_state=drop_penalty_state,
    )
    res = _ingest_in_format(payload, fmt)
    assert res.valid is True
    assert res.canonical_problem.drop_enabled is drop_enabled
    assert res.canonical_problem.task_eligibility == {"T1": expected_eligibility}
    assert res.canonical_problem.drop_penalties == expected_penalties


@pytest.mark.parametrize("fmt", ["csv", "xlsx", "json"])
@pytest.mark.parametrize(
    ("drop_enabled", "allow_drop_state", "drop_penalty_state", "expected_column", "expected_cell", "expected_field"),
    [
        # drop_enabled=True, allow_drop omitted/empty/true => effective_allow_drop=True => missing/empty drop_penalty must fail closed
        (True, "omitted", "omitted", "drop_penalty", "A2", "drop_penalty"),
        (True, "omitted", "empty", "drop_penalty", "B2", "drop_penalty"),
        (True, "empty", "omitted", "drop_penalty", "A2", "drop_penalty"),
        (True, "empty", "empty", "drop_penalty", "C2", "drop_penalty"),
        (True, "true", "omitted", "drop_penalty", "A2", "drop_penalty"),
        (True, "true", "empty", "drop_penalty", "C2", "drop_penalty"),
        # drop_enabled=True, allow_drop=False + drop_penalty present => DROP_POLICY_VIOLATION on drop_penalty
        (True, "false", "present", "drop_penalty", "C2", "drop_penalty"),
        # drop_enabled=False + allow_drop=True or drop_penalty present => DROP_POLICY_VIOLATION
        (False, "true", "omitted", "allow_drop", "B2", "allow_drop"),
        (False, "true", "empty", "allow_drop", "B2", "allow_drop"),
        (False, "true", "present", "allow_drop", "B2", "allow_drop"),
        (False, "omitted", "present", "drop_penalty", "B2", "drop_penalty"),
        (False, "empty", "present", "drop_penalty", "C2", "drop_penalty"),
        (False, "false", "present", "drop_penalty", "C2", "drop_penalty"),
    ],
)
def test_n20c_drop_policy_error_matrix_csv_xlsx_json(
    fmt: str,
    drop_enabled: bool,
    allow_drop_state: str,
    drop_penalty_state: str,
    expected_column: str,
    expected_cell: str,
    expected_field: str,
):
    payload = _build_drop_policy_payload(
        drop_enabled=drop_enabled,
        allow_drop_state=allow_drop_state,
        drop_penalty_state=drop_penalty_state,
    )
    expected_file = {"csv": "tasks.csv", "xlsx": "matrix.xlsx", "json": "matrix.json"}[fmt]
    with pytest.raises(P2AIngestionError) as exc:
        _ingest_in_format(payload, fmt)
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_file=expected_file,
        expected_sheet="tasks",
        expected_row=2,
        expected_column=expected_column,
        expected_cell=expected_cell,
        expected_field=expected_field,
    )


def test_n21_drop_option_in_eligible_resources_or_costs_rejected():
    payload = _base_valid_payload()
    payload["tasks"][0]["eligible_resources"] = "R1, DROP"
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="tasks",
        expected_row=2,
        expected_field="eligible_resources",
    )

    payload2 = _base_valid_payload()
    payload2["costs"].append({"task_id": "T1", "resource_id": "DROP", "cost": 100})
    with pytest.raises(P2AIngestionError) as exc2:
        ingest_p2a_csv(export_p2a_csv_bundle(payload2))
    _assert_issue_contract(
        exc2,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="costs",
        expected_row=8,
        expected_field="resource_id",
    )


def test_n22_drop_disabled_insufficient_total_capacity():
    payload = copy.deepcopy(EQUIVALENCE_VECTORS["V04_DROP_DISABLED_TURKISH_SYNONYMS_8_DECIMALS"]["payload"])
    payload["resources"][0]["kapasite"] = 0
    payload["resources"][1]["kapasite"] = 1  # Total cap 1 < 2 tasks
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="DROP_POLICY_VIOLATION",
        expected_sheet="resources",
        expected_field="capacity",
    )


# --- N23-N26: Workload range & numeric formatting ---

def test_n23_min_workload_exceeds_max_workload():
    payload = copy.deepcopy(EQUIVALENCE_VECTORS["V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP"]["payload"])
    payload["resources"][0]["min_workload"] = 10
    payload["resources"][0]["max_workload"] = 5
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(export_p2a_xlsx_bytes(payload))
    _assert_issue_contract(
        exc,
        expected_code="INVALID_WORKLOAD_RANGE",
        expected_sheet="resources",
        expected_row=2,
        expected_column="max_workload",
        expected_cell="D2",
        expected_field="max_workload",
    )


def test_n24_negative_workload_rejected():
    payload = copy.deepcopy(EQUIVALENCE_VECTORS["V03_WORKLOAD_BOUNDS_ELIGIBILITY_AND_CUSTOM_DROP"]["payload"])
    payload["tasks"][0]["workload"] = -2
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="INVALID_WORKLOAD_RANGE",
        expected_sheet="tasks",
        expected_row=2,
        expected_column="workload",
        expected_cell="B2",
        expected_field="workload",
    )


@pytest.mark.parametrize(
    "bad_token",
    ["1.5", "-1", "+2", "01", "1e3", "1E+2", "1,000", "NaN", "Infinity", "-Infinity", "true"],
)
def test_n25_invalid_integer_tokens_in_capacity(bad_token: str):
    payload = _base_valid_payload()
    payload["resources"][0]["capacity"] = bad_token
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="INVALID_NUMBER_FORMAT",
        expected_sheet="resources",
        expected_row=2,
        expected_column="capacity",
        expected_cell="B2",
        expected_field="capacity",
    )


@pytest.mark.parametrize(
    "bad_cost",
    ["12,5", "1,000.50", "1e-5", "1E3", "NaN", "Inf", "-Inf", "+10.5", "01.5", ".5", "5.", "1.123456789", "-5.0"],
)
def test_n26_invalid_decimal_tokens_in_costs(bad_cost: str):
    payload = _base_valid_payload()
    payload["costs"][0]["cost"] = bad_cost
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="INVALID_NUMBER_FORMAT",
        expected_sheet="costs",
        expected_row=2,
        expected_column="cost",
        expected_cell="C2",
        expected_field="cost",
    )


def test_n27_xlsx_numeric_precision_15_digit_guard():
    payload = copy.deepcopy(EQUIVALENCE_VECTORS["V01_MINIMAL_DEFAULTS"]["payload"])
    raw_xlsx = export_p2a_xlsx_bytes(payload)

    # 16-digit integer written as numeric cell in XLSX must be rejected
    wb = load_workbook(io.BytesIO(raw_xlsx))
    wb["resources"]["B2"] = 9007199254740991
    out = io.BytesIO()
    wb.save(out)
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(out.getvalue())
    _assert_issue_contract(
        exc,
        expected_code="XLSX_NUMERIC_PRECISION",
        expected_sheet="resources",
        expected_row=2,
        expected_cell="B2",
        expected_field="capacity",
    )

    # Same 16-digit integer written as text cell in XLSX is accepted and matches CSV
    wb2 = load_workbook(io.BytesIO(raw_xlsx))
    wb2["resources"]["B2"] = "9007199254740991"
    out2 = io.BytesIO()
    wb2.save(out2)
    res = ingest_p2a_xlsx(out2.getvalue())
    assert res.canonical_problem.capacities["R1"] == 9007199254740991


# --- N28-N32: Formula injection, XLSX formulas, external links, ZIP bombs ---

@pytest.mark.parametrize(" malicious", ["=1+1", "+SUM(A1:A2)", "-cmd|'/c calc'!A0", "@SUM(A1)", "  =HYPERLINK(\"http://evil\")", "\t=1+1"])
def test_n28_csv_formula_injection_rejected_before_solver(malicious: str):
    payload = _base_valid_payload()
    payload["resources"][0]["resource_id"] = malicious
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(export_p2a_csv_bundle(payload))
    _assert_issue_contract(
        exc,
        expected_code="FORMULA_INJECTION_RISK",
        expected_sheet="resources",
        expected_row=2,
        expected_column="resource_id",
        expected_cell="A2",
        expected_field="resource_id",
    )


def test_n29_xlsx_cell_formula_rejected_with_exact_coordinate():
    raw_xlsx = export_p2a_xlsx_bytes(_base_valid_payload())
    wb = load_workbook(io.BytesIO(raw_xlsx))
    wb["costs"]["C3"] = "=10+5"
    out = io.BytesIO()
    wb.save(out)
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(("formulas.xlsx", out.getvalue()))
    _assert_issue_contract(
        exc,
        expected_code="FORMULA_FORBIDDEN",
        expected_file="formulas.xlsx",
        expected_sheet="costs",
        expected_row=3,
        expected_column="C",
        expected_cell="C3",
    )


def test_n30_xlsx_external_links_and_hyperlinks_rejected():
    raw_xlsx = export_p2a_xlsx_bytes(_base_valid_payload())

    # Inject external relationship into xl/_rels/workbook.xml.rels
    buf = io.BytesIO()
    with ZipFile(io.BytesIO(raw_xlsx)) as src, ZipFile(buf, "w", ZIP_DEFLATED) as dst:
        for info in src.infolist():
            content = src.read(info.filename)
            if info.filename == "xl/_rels/workbook.xml.rels":
                content = content.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rId999" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/externalLink" Target="http://evil.example/ext.xlsx" TargetMode="External"/></Relationships>',
                )
            dst.writestr(info.filename, content)

    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_xlsx(("extlink.xlsx", buf.getvalue()))
    _assert_issue_contract(exc, expected_code="EXTERNAL_LINK_FORBIDDEN", expected_file="extlink.xlsx")


def test_n31_zip_traversal_symlink_encryption_and_crc_rejected():
    for member_name, mode, encrypted in (
        ("../traversal.xml", 0, False),
        ("symlink.xml", stat.S_IFLNK | 0o777, False),
        ("encrypted.xml", 0, True),
    ):
        buf = io.BytesIO()
        with ZipFile(buf, "w", ZIP_STORED) as zf:
            info = ZipInfo(member_name)
            info.external_attr = mode << 16
            zf.writestr(info, b"<xml/>")
        raw = bytearray(buf.getvalue())
        if encrypted:
            for sig, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
                pos = raw.index(sig)
                raw[pos + offset] |= 1
        with pytest.raises(P2AIngestionError) as exc:
            ingest_p2a_xlsx(("bad.xlsx", bytes(raw)))
        _assert_issue_contract(exc, expected_code="INVALID_XLSX_ARCHIVE", expected_file="bad.xlsx")


def test_n32_zip_bomb_compression_ratio_and_uncompressed_limit():
    # 1. Compression ratio > 200x (500 KB of 'A' compresses to < 1 KB, ratio > 500x)
    buf_ratio = io.BytesIO()
    with ZipFile(buf_ratio, "w", ZIP_DEFLATED) as zf:
        zf.writestr("xl/bomb.xml", b"A" * 500_000)
    with pytest.raises(P2AIngestionError) as exc_ratio:
        ingest_p2a_xlsx(("ratio_bomb.xlsx", buf_ratio.getvalue()))
    _assert_issue_contract(exc_ratio, expected_code="IMPORT_ZIP_LIMIT", expected_file="ratio_bomb.xlsx")

    # 2. Uncompressed total > 15 MB while keeping ratio <= 200 and file <= 5 MB
    # Create 4 members of ~3.9 MB each with random chunk mixed with compressible data
    chunk_random = os.urandom(25_000)
    member_payload = (chunk_random + b"X" * 375_000) * 10  # 4,000,000 bytes uncompressed
    buf_size = io.BytesIO()
    with ZipFile(buf_size, "w", ZIP_DEFLATED) as zf:
        for i in range(4):
            zf.writestr(f"xl/part_{i}.xml", member_payload)
    assert len(buf_size.getvalue()) < MAX_FILE_BYTES
    with pytest.raises(P2AIngestionError) as exc_size:
        ingest_p2a_xlsx(("size_bomb.xlsx", buf_size.getvalue()))
    _assert_issue_contract(exc_size, expected_code="IMPORT_ZIP_LIMIT", expected_file="size_bomb.xlsx")


# --- N33-N35: File/row/cell limits, value_preview truncation, and isolated worker ---

def test_n33_file_cell_and_row_limits():
    # File > 5 MB
    files = export_p2a_csv_bundle(_base_valid_payload())
    files["costs"] = ("costs.csv", b"a" * (MAX_FILE_BYTES + 1))
    with pytest.raises(P2AIngestionError) as exc_file:
        ingest_p2a_csv(files)
    _assert_issue_contract(exc_file, expected_code="IMPORT_FILE_LIMIT", expected_file="costs.csv")

    # Cell > 500 chars + verify sensitive data truncation in value_preview
    secret_long = "SECRET_TOKEN_" + ("X" * 600)
    payload_cell = _base_valid_payload()
    payload_cell["resources"][0]["skills"] = secret_long
    with pytest.raises(P2AIngestionError) as exc_cell:
        ingest_p2a_csv(export_p2a_csv_bundle(payload_cell))
    issue = _assert_issue_contract(
        exc_cell,
        expected_code="IMPORT_TEXT_LIMIT",
        expected_sheet="resources",
        expected_row=2,
        expected_cell="C2",
    )
    assert len(issue["value_preview"]) <= MAX_VALUE_PREVIEW_LENGTH
    assert secret_long not in issue["message"]

    # Resources > 100
    rows_res = [["resource_id", "capacity"]] + [[f"R{i}", "1"] for i in range(MAX_RESOURCES + 1)]
    files_res = export_p2a_csv_bundle(_base_valid_payload())
    files_res["resources"] = ("resources.csv", _csv_from_rows(rows_res))
    with pytest.raises(P2AIngestionError) as exc_res:
        ingest_p2a_csv(files_res)
    _assert_issue_contract(
        exc_res,
        expected_code="IMPORT_ROW_LIMIT",
        expected_file="resources.csv",
        expected_sheet="resources",
        expected_row=MAX_RESOURCES + 2,
    )

    # Tasks > 500
    rows_tasks = [["task_id"]] + [[f"T{i}"] for i in range(MAX_TASKS + 1)]
    files_tasks = export_p2a_csv_bundle(_base_valid_payload())
    files_tasks["tasks"] = ("tasks.csv", _csv_from_rows(rows_tasks))
    with pytest.raises(P2AIngestionError) as exc_tasks:
        ingest_p2a_csv(files_tasks)
    _assert_issue_contract(
        exc_tasks,
        expected_code="IMPORT_ROW_LIMIT",
        expected_file="tasks.csv",
        expected_sheet="tasks",
        expected_row=MAX_TASKS + 2,
    )


def test_n34_exact_scale_ceiling_500_tasks_100_resources_50000_costs():
    """Verify maximum allowed scale (500 tasks, 100 resources, 50,000 cost rows) succeeds, and 50,001 fails."""
    res_rows = [["resource_id", "capacity"]] + [[f"R{r:03d}", "10"] for r in range(MAX_RESOURCES)]
    task_rows = [["task_id", "workload", "allow_drop"]] + [[f"T{t:03d}", "1", "false"] for t in range(MAX_TASKS)]
    cost_rows = [["task_id", "resource_id", "cost"]]
    for t in range(MAX_TASKS):
        tid = f"T{t:03d}"
        for r in range(MAX_RESOURCES):
            cost_rows.append([tid, f"R{r:03d}", "1.5"])

    assert len(cost_rows) - 1 == MAX_COST_ROWS
    files = {
        "resources": ("resources.csv", _csv_from_rows(res_rows)),
        "tasks": ("tasks.csv", _csv_from_rows(task_rows)),
        "costs": ("costs.csv", _csv_from_rows(cost_rows)),
    }
    result = ingest_p2a_csv(files)
    assert result.valid is True
    assert result.counts == {"resources": 100, "tasks": 500, "costs": 50_000}

    # Adding 1 extra cost row (50,001) exceeds MAX_COST_ROWS and fails closed
    cost_rows.append(["T000", "R000", "2.0"])
    files["costs"] = ("costs.csv", _csv_from_rows(cost_rows))
    with pytest.raises(P2AIngestionError) as exc:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc,
        expected_code="IMPORT_ROW_LIMIT",
        expected_file="costs.csv",
        expected_sheet="costs",
        expected_row=MAX_COST_ROWS + 2,
    )


def test_n35_isolated_subprocess_worker_success_and_resource_limits(monkeypatch):
    files = export_p2a_csv_bundle(_base_valid_payload())
    res_dict = asyncio.run(ingest_p2a_isolated(files))
    assert res_dict["valid"] is True
    assert res_dict["canonical_digest"] == PINNED_DIGESTS["V02_SKILLS_AND_MIXED_ALLOW_DROP"]

    # Verify subprocess RLIMIT_AS memory enforcement kills runaway allocation with 413 IMPORT_RESOURCE_LIMIT
    from qit_solver.business import p2a_ingestion as mod
    actual_exec = asyncio.create_subprocess_exec

    async def fake_worker(*_args, **kwargs):
        return await actual_exec(sys.executable, "-c", "a = bytearray(600 * 1024 * 1024)", **kwargs)

    monkeypatch.setattr(mod.asyncio, "create_subprocess_exec", fake_worker)
    with pytest.raises(P2AIngestionError) as exc:
        asyncio.run(ingest_p2a_isolated(files))
    assert exc.value.code == "IMPORT_RESOURCE_LIMIT"
    assert exc.value.status == 413


def test_n36_csv_multiline_quoted_cell_physical_line_number_and_logical_row_limit():
    """Verify csv.reader.line_num preserves physical CSV line numbers while ROW_LIMITS uses logical records."""
    from qit_solver.business.p2a_ingestion import _read_csv_table

    # 1. Multiline quoted cell in record 1 (physical lines 2-3) shifts record 2 to physical line 4:
    # An invalid integer in record 2 must report physical row=4, cell='B4' (not logical row=3).
    files = export_p2a_csv_bundle(_base_valid_payload())
    multiline_resources_csv = (
        "resource_id,capacity,skills\r\n"
        "\"R1\r\nLine2\",2,python\r\n"
        "R2,-5,sql\r\n"
    ).encode("utf-8")
    parsed_rows = _read_csv_table(multiline_resources_csv, "resources", "resources.csv", IngestionBudget())
    assert len(parsed_rows) == 3  # 1 header + 2 logical records
    assert parsed_rows[0][0].row == 1
    assert parsed_rows[1][0].row == 3
    assert parsed_rows[2][0].row == 4
    assert parsed_rows[2][1].cell == "B4"

    # If record 1 (physical lines 2-3) has a control char (newline) in skills, it is reported at physical row=3, cell='C3':
    files["resources"] = ("resources.csv", (
        "resource_id,capacity,skills\r\n"
        "R1,2,\"python,\r\nml\"\r\n"
        "R2,2,sql\r\n"
    ).encode("utf-8"))
    with pytest.raises(P2AIngestionError) as exc_line:
        ingest_p2a_csv(files)
    _assert_issue_contract(
        exc_line,
        expected_code="INVALID_LIST_FORMAT",
        expected_file="resources.csv",
        expected_sheet="resources",
        expected_row=3,
        expected_column="skills",
        expected_cell="C3",
        expected_field="skills",
    )

    # 2. Metadata has ROW_LIMITS["metadata"] == 1 logical data record.
    # A single logical data record spanning 3 physical lines (lines 2..4) must NOT trigger metadata row-limit error in _read_csv_table,
    # whereas a second logical data record on physical line 4 MUST trigger INVALID_IMPORT_SCHEMA at physical row=4, cell='A4'.
    one_logical_multiline_meta = (
        "schema_version,problem_id\r\n"
        "QITBusinessIngestionV1,\"multi\r\nline\r\nid\"\r\n"
    ).encode("utf-8")
    meta_rows = _read_csv_table(one_logical_multiline_meta, "metadata", "metadata.csv", IngestionBudget())
    assert len(meta_rows) == 2  # 1 header + 1 logical data row (spanning physical lines 2..4)
    assert meta_rows[1][0].row == 4

    two_logical_meta = (
        "schema_version,problem_id\r\n"
        "QITBusinessIngestionV1,\"multi\r\nline\"\r\n"
        "QITBusinessIngestionV1,second_row\r\n"
    ).encode("utf-8")
    with pytest.raises(P2AIngestionError) as exc_meta_limit:
        _read_csv_table(two_logical_meta, "metadata", "metadata.csv", IngestionBudget())
    _assert_issue_contract(
        exc_meta_limit,
        expected_code="INVALID_IMPORT_SCHEMA",
        expected_file="metadata.csv",
        expected_sheet="metadata",
        expected_row=4,
        expected_cell="A4",
    )
