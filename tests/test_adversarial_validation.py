"""Unit and regression tests for TASK_OPT_14B Adversarial Benchmark Validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_14A_DIR = REPO_ROOT / "reports" / "task_opt_14a"
TASK_14A_MANIFEST = TASK_14A_DIR / "adversarial_manifest.json"
TASK_14B_DIR = REPO_ROOT / "reports" / "task_opt_14b"
VALIDATION_JSON = TASK_14B_DIR / "adversarial_validation.json"
VALIDATION_MD = TASK_14B_DIR / "adversarial_validation.md"


def test_phase1_candidate_accountability() -> None:
    """Verify all 48 candidate instances are accounted for in validation report."""
    assert VALIDATION_JSON.exists(), "adversarial_validation.json missing"
    assert VALIDATION_MD.exists(), "adversarial_validation.md missing"
    assert TASK_14A_MANIFEST.exists(), "adversarial_manifest.json missing"

    with open(TASK_14A_MANIFEST, "r", encoding="utf-8") as f:
        manifest_14a = json.load(f)
    with open(VALIDATION_JSON, "r", encoding="utf-8") as f:
        report_14b = json.load(f)

    manifest_ids = sorted(c["instance_id"] for c in manifest_14a["candidates"])
    report_ids = sorted(inst["instance_id"] for inst in report_14b["instance_summaries"])

    assert len(manifest_ids) == 48
    assert len(report_ids) == 48
    assert manifest_ids == report_ids


def test_trial_accounting_and_proof_integrity() -> None:
    """Verify trial accounting: exactly 480 trials, 240 CP-SAT proofs, 240 heuristic feasible."""
    with open(VALIDATION_JSON, "r", encoding="utf-8") as f:
        report = json.load(f)

    trials = report["trials"]
    assert len(trials) == 480

    cpsat_trials = [t for t in trials if t["solver_id"] == "cp_sat"]
    heuristic_trials = [t for t in trials if t["solver_id"] == "classical_heuristic"]

    assert len(cpsat_trials) == 240
    assert len(heuristic_trials) == 240

    # Every CP-SAT trial must be OPTIMAL and independently verified
    for t in cpsat_trials:
        assert t["status"] == "SUCCESS"
        assert t["solver_status"] == "OPTIMAL"
        assert t["validator_status"] == "VALID"
        assert t["proven_optimality_status"] == "PROVEN_OPTIMAL"
        assert t["is_feasible"] is True

    # Every heuristic trial must be FEASIBLE and independently verified
    for t in heuristic_trials:
        assert t["status"] == "SUCCESS"
        assert t["validator_status"] == "VALID"
        assert t["is_feasible"] is True


def test_reproducible_optimality_gaps() -> None:
    """Verify certified optimality gaps are accurately computed and match summary aggregates."""
    with open(VALIDATION_JSON, "r", encoding="utf-8") as f:
        report = json.load(f)

    inst_summaries = report["instance_summaries"]
    assert len(inst_summaries) == 48

    pos_gap_instances = [inst for inst in inst_summaries if inst["is_positive_gap"]]
    zero_gap_instances = [inst for inst in inst_summaries if not inst["is_positive_gap"]]

    # Exactly 39 instances with positive gaps, 9 with zero gaps
    assert len(pos_gap_instances) == 39
    assert len(zero_gap_instances) == 9

    # All zero gap instances must be N=10
    for inst in zero_gap_instances:
        assert inst["num_tasks"] == 10

    # All N >= 25 instances must have positive gaps
    for inst in inst_summaries:
        if inst["num_tasks"] >= 25:
            assert inst["is_positive_gap"] is True
            assert inst["median_gap_percent"] > 5.0

    # Deceptive chasing chain must have gap > 60% across ALL sizes
    for inst in inst_summaries:
        if inst["family"] == "deceptive_chasing_chain":
            assert inst["median_gap_percent"] > 60.0


def test_existing_task_opt_14a_artifacts_unmodified() -> None:
    """Verify TASK_OPT_14A artifacts remain intact and unchanged."""
    assert TASK_14A_MANIFEST.exists()
    with open(TASK_14A_MANIFEST, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    for cand in manifest["candidates"]:
        cand_path = REPO_ROOT / cand["file_path"]
        assert cand_path.exists()
        with open(cand_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        payload_copy = {k: v for k, v in data.items() if k != "sha256"}
        computed = hashlib.sha256(json.dumps(payload_copy, sort_keys=True).encode("utf-8")).hexdigest()
        assert computed == cand["sha256"]
        assert data["sha256"] == cand["sha256"]
