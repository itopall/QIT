"""TASK_OPT_21C: Automated evidence integrity and consistency test suite."""

import hashlib
import json
import math
import os
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS_PATH = os.path.join(ROOT, "reports/task_opt_21a/pilot_results.json")
REPORT_PATH = os.path.join(ROOT, "reports/task_opt_21a/pilot_validation_report.md")
MANIFEST_PATH = os.path.join(ROOT, "experiments/p1/task_opt_21a/instances/pilot_manifest.json")
PARITY_PATH = os.path.join(ROOT, "experiments/p1/task_opt_21a/cross_surface_parity_results.json")


@pytest.fixture(scope="module")
def pilot_data():
    assert os.path.exists(RESULTS_PATH), f"Results file missing: {RESULTS_PATH}"
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def report_text():
    assert os.path.exists(REPORT_PATH), f"Report file missing: {REPORT_PATH}"
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        return f.read()


INSTANCES_REL = os.path.join("experiments", "p1", "task_opt_21a", "instances")


def _resolve_manifest_path(recorded: str) -> str:
    """Manifest, örnek dosyaları üretildiği makinedeki mutlak yolla kaydeder
    (ör. /home/<kullanıcı>/QIT/experiments/...). Kanıt dosyası değiştirilmez; kayıtlı
    yol manifestin kendi dizinini gösteriyorsa dosya bu repo köküne göre çözülür.
    Böylece test CI'da ve başka worktree'lerde de doğru dosyayı okur."""
    if not os.path.isabs(recorded):
        return os.path.join(ROOT, recorded)
    if os.path.dirname(recorded).endswith(os.sep + INSTANCES_REL):
        return os.path.join(ROOT, INSTANCES_REL, os.path.basename(recorded))
    return recorded


def test_pilot_results_and_manifest_hash_integrity():
    assert os.path.exists(MANIFEST_PATH)
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert len(manifest) == 36

    for item in manifest:
        filepath = _resolve_manifest_path(item["filepath"])
        assert os.path.exists(filepath), f"Instance file missing: {filepath}"
        with open(filepath, "rb") as fp:
            digest = hashlib.sha256(fp.read()).hexdigest()
        assert digest == item["sha256"], f"Digest mismatch on {item['problem_id']}"


def test_memory_metric_consistency(pilot_data, report_text):
    runs = pilot_data["primary_runs"]
    raw_rss_values = [r["peak_rss_mb"] for r in runs]
    assert len(raw_rss_values) == 36
    # All runs record the process high-water mark of 354.37 MiB
    assert all(rss == 354.37 for rss in raw_rss_values)

    # Narrative report must cite the 354.37 MiB raw measurement
    assert "354.37 MiB" in report_text
    # Any mention of 106.84 MiB must be explicitly qualified as a retracted/superseded draft figure
    if "106.84 MiB" in report_text:
        assert "unverified historical draft figure" in report_text
        assert "retracted" in report_text


def test_summary_metrics_aggregate_consistency(pilot_data):
    summary = pilot_data["summary"]
    runs = pilot_data["primary_runs"]

    assert summary["primary_runs_completed"] == len(runs)
    assert summary["primary_runs_planned"] == 36
    assert summary["feasible_runs"] == sum(1 for r in runs if r["is_feasible"])
    assert summary["proven_optimal_count"] == sum(1 for r in runs if r["proof_status"] == "PROVEN_OPTIMAL")
    assert summary["feasible_not_proven_count"] == sum(
        1 for r in runs if r["is_feasible"] and r["proof_status"] != "PROVEN_OPTIMAL"
    )

    # N=500 percentiles
    n500_runs = [r for r in runs if r["scale"] == "large"]
    assert len(n500_runs) == 12
    times = sorted(r["solver_runtime_ms"] for r in n500_runs)

    def interp(vals, p):
        n = len(vals)
        pos = p * (n - 1)
        base = int(pos)
        rest = pos - base
        if base + 1 < n:
            return vals[base] + rest * (vals[base + 1] - vals[base])
        return vals[base]

    med = round(interp(times, 0.50), 2)
    p95 = round(interp(times, 0.95), 2)
    assert summary["n500_median_solver_ms"] == med
    assert summary["n500_p95_solver_ms"] == p95


def test_timeout_case_recalculated_gap_and_pigeonhole(pilot_data):
    runs = pilot_data["primary_runs"]
    t_runs = [r for r in runs if r["problem_id"] == "PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023"]
    assert len(t_runs) == 1
    tr = t_runs[0]

    assert tr["solver_status"] == "FEASIBLE"
    assert tr["proof_status"] == "NONE"
    assert tr["objective_value"] == 5332.8
    assert tr["best_objective_bound"] == 279.1
    # Check exact gap arithmetic
    assert math.isclose(tr["optimality_gap"], 5332.8 - 279.1, rel_tol=1e-9)
    assert tr["assigned_task_count"] == 93
    assert tr["dropped_task_count"] == 7

    # Load problem instance and verify the pigeonhole counting structure
    inst_path = os.path.join(ROOT, "experiments/p1/task_opt_21a/instances/PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023.json")
    with open(inst_path, "r", encoding="utf-8") as fp:
        inst = json.load(fp)

    rare_skills = {"security", "cloud_arch"}
    rare_res = [r for r, s in inst["available_skills"].items() if set(s) & rare_skills]
    rare_tasks = [t for t, s in inst["required_skills"].items() if set(s) & rare_skills]

    assert len(rare_res) == 3
    assert len(rare_tasks) == 23
    total_rare_capacity = sum(inst["capacities"][r] for r in rare_res)
    assert total_rare_capacity == 18

    # Verify that no resource outside rare_res possesses any rare skill
    other_res = [r for r in inst["resources"] if r not in rare_res]
    for r in other_res:
        assert not (set(inst["available_skills"][r]) & rare_skills)

    # Pigeonhole principle mathematically mandates at least 23 - 18 = 5 drops
    min_mandatory_drops = len(rare_tasks) - total_rare_capacity
    assert min_mandatory_drops == 5


def test_evidence_retention_inventory_boundaries(report_text):
    assert os.path.exists(PARITY_PATH)
    with open(PARITY_PATH, "r", encoding="utf-8") as fp:
        parity = json.load(fp)
    assert len(parity) == 4
    for p in parity:
        assert p["all_assignments_identical"] is True

    # Narrative report must clearly document evidence retention boundaries
    assert "Evidence Retention Boundaries" in report_text
    assert "4 representative instances" in report_text or "4 representative cross-surface instances" in report_text


def test_cross_surface_parity_scope_documented(report_text):
    # Narrative report must clarify that web decision was backend endpoint testing, not browser DOM
    assert "Scope Boundary Notice" in report_text or "Web Surface Environment" in report_text
    assert "browser DOM" in report_text
