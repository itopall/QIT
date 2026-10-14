"""Preparation checks only. These are not P01-P15 pilot executions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from qit_solver.business.production_v2 import import_v2
from scripts.task28a_pilot_oracle import check_schedule, exhaustive_optimum


ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "task28a"
KINDS = ("machines", "jobs", "calendar", "metadata")


def canonical_bytes(problem: dict) -> bytes:
    return json.dumps(problem, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


@pytest.mark.parametrize("name", ["base", "variant_a", "variant_b", "p14_scale"])
def test_fixture_csv_xlsx_and_reference_digest(name: str) -> None:
    folder = ROOT / name
    expected = json.loads((folder / "canonical.json").read_text(encoding="utf-8"))
    csv_files = {kind: (f"{kind}.csv", (folder / f"{kind}.csv").read_bytes()) for kind in KINDS}
    csv_result = import_v2(csv_files)
    xlsx_result = import_v2({"workbook": ("pilot.xlsx", (folder / "pilot.xlsx").read_bytes())})
    assert csv_result["canonical_problem"] == expected == xlsx_result["canonical_problem"]
    manifest = json.loads((ROOT / "sha256.json").read_text(encoding="utf-8"))[name]
    assert hashlib.sha256(canonical_bytes(expected)).hexdigest() == manifest["canonical_sha256"]
    assert {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in folder.iterdir() if path.is_file()} == manifest["files"]


def test_independent_oracle_witness_optimum_and_variants() -> None:
    base = json.loads((ROOT / "base" / "canonical.json").read_text(encoding="utf-8"))
    witness = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 0, "completion_time": 3},
        {"job_id": "J2", "machine_id": "M3", "start_time": 2, "completion_time": 5},
        {"job_id": "J3", "machine_id": "M3", "start_time": 8, "completion_time": 10},
        {"job_id": "J4", "machine_id": "M2", "start_time": 7, "completion_time": 9},
    ]
    assert check_schedule(base, witness, 10) == []
    optimum, optimal_witness = exhaustive_optimum(base)
    assert optimum is not None and optimal_witness is not None
    assert check_schedule(base, optimal_witness, optimum) == []
    variant_a = json.loads((ROOT / "variant_a" / "canonical.json").read_text(encoding="utf-8"))
    a_optimum, a_witness = exhaustive_optimum(variant_a)
    assert a_optimum is not None and check_schedule(variant_a, a_witness, a_optimum) == []
    variant_b = json.loads((ROOT / "variant_b" / "canonical.json").read_text(encoding="utf-8"))
    assert exhaustive_optimum(variant_b) == (None, None)
    operation = json.loads((ROOT / "variant_c_operation.json").read_text(encoding="utf-8"))
    assert operation == {"type": "machine_unavailable", "machine": "M3"}
    assert base["job_eligibility"]["J2"] == ["M3"]


def test_oracle_rejects_each_hard_rule_and_ignores_due() -> None:
    problem = json.loads((ROOT / "base" / "canonical.json").read_text(encoding="utf-8"))
    plan = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 0, "completion_time": 3},
        {"job_id": "J2", "machine_id": "M3", "start_time": 2, "completion_time": 5},
        {"job_id": "J3", "machine_id": "M3", "start_time": 8, "completion_time": 10},
        {"job_id": "J4", "machine_id": "M2", "start_time": 7, "completion_time": 9},
    ]
    assert check_schedule(problem, plan, 10) == []
    assert any("missing" in e for e in check_schedule(problem, plan[:-1]))
    assert any("duplicate" in e for e in check_schedule(problem, plan + [plan[0]]))
    changes = [
        (1, {"machine_id": "M1"}, "ineligible"),
        (0, {"completion_time": 4}, "duration"),
        (1, {"start_time": 1}, "release"),
        (0, {"start_time": 3, "completion_time": 6}, "maintenance"),
        (0, {"start_time": 5, "completion_time": 8}, "available window"),
        (3, {"start_time": 11, "completion_time": 13}, "horizon"),
        (2, {"start_time": 2, "completion_time": 4}, "overlap"),
    ]
    for index, update, marker in changes:
        modified = [dict(row) for row in plan]
        modified[index].update(update)
        assert any(marker in error for error in check_schedule(problem, modified)), marker
    assert any("makespan mismatch" in e for e in check_schedule(problem, plan, 9))
    late_due = json.loads(json.dumps(problem))
    late_due["due_dates"] = {job: 0 for job in late_due["jobs"]}
    assert check_schedule(late_due, plan, 10) == []


def test_p14_scale_has_an_independent_feasible_witness() -> None:
    problem = json.loads((ROOT / "p14_scale" / "canonical.json").read_text(encoding="utf-8"))
    plan = [{"job_id": job, "machine_id": "M127" if index % 2 == 0 else "M128",
             "start_time": 2 * (index // 2), "completion_time": 2 * (index // 2) + 1}
            for index, job in enumerate(problem["jobs"])]
    assert check_schedule(problem, plan, 11) == []
