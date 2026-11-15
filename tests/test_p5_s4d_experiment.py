"""P5/S4-d birim ve entegrasyon testleri (Issue #166)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from qit_solver import p5_s4d_experiment as s4d

MANIFEST_PATH = Path("reports/p5_s4c_manifest.json")
DESIGN_PATH = Path("reports/p5_s4c_design.json")


def test_frozen_artifacts_sha():
    """S4-c dondurulmuş manifest ve design SHA-256 değerlerinin doğrulanması."""
    res = s4d.verify_frozen_artifacts(MANIFEST_PATH, DESIGN_PATH)
    assert res["all_passed"] is True
    assert res["status"] == "PASS"
    assert res["manifest_sha256"] == s4d.FROZEN_MANIFEST_SHA256
    assert res["matrix_sha256"] == s4d.FROZEN_MATRIX_SHA256
    assert res["design_sha256"] == s4d.FROZEN_DESIGN_SHA256


def test_preflight_checks_pass(tmp_path):
    """Başlama öncesi 8 kritik kontrolün PASS vermesi."""
    res = s4d.run_preflight_checks(MANIFEST_PATH, DESIGN_PATH, tmp_path)
    assert res["decision"] == "PASS"
    assert res["all_passed"] is True
    assert len(res["gates"]) == 8
    assert all(res["gates"].values())


def test_resume_without_duplicate(tmp_path):
    """Kesinti ve resume durumunda çift kayıt üretilmediğinin doğrulanması."""
    chk_file = tmp_path / "test_raw.jsonl"
    store = s4d.s4c.CheckpointStore(chk_file)

    mock_runs = [
        {"run_key": f"mock_run_{i}", "val": i * 10}
        for i in range(5)
    ]

    # İlk 3 koşu
    for r in mock_runs[:3]:
        store.append(r)
    assert store.completed_count == 3

    # Resume simülasyonu
    store2 = s4d.s4c.CheckpointStore(chk_file)
    pending = store2.pending(mock_runs)
    assert len(pending) == 2
    assert [p["run_key"] for p in pending] == ["mock_run_3", "mock_run_4"]

    for p in pending:
        store2.append(p)
    assert store2.completed_count == 5
    assert len(store2.pending(mock_runs)) == 0


def test_statistical_analysis_mock():
    """Mock kayıtlarla istatistiksel analiz ve Holm düzeltmesi testi."""
    mock_records = []
    # 3 katman x 2 seed x 3 algoritma x 2 bütçe
    for tier in ("ctl_n60_low", "mid_n100_low", "hard_n120_low"):
        for seed in (20261200, 20269119):
            inst_id = f"{tier}_s{seed}"
            for b_name, b_sec in (("tight", 3.0), ("standard", 10.0)):
                for solver, obj in (("cp_sat", 100.0), ("adaptive_lns_matched", 110.0), ("lns_qaoa", 120.0)):
                    mock_records.append({
                        "run_key": f"{inst_id}__{solver}__{b_name}__r0",
                        "instance_id": inst_id,
                        "scale_tier": tier,
                        "n": 60,
                        "band": "LOW",
                        "seed": seed,
                        "solver": solver,
                        "budget_name": b_name,
                        "wall_budget": b_sec,
                        "replicate_index": 0,
                        "is_timing_replicate": False,
                        "status": "OPTIMAL" if solver == "cp_sat" else "FEASIBLE",
                        "validation_status": "VALID",
                        "is_success": True,
                        "objective": obj,
                        "initial_objective": 200.0,
                        "proc_wall": 1.0,
                        "solve_seconds": 1.0,
                        "cost_at_wall": {"used_time": 1.0, "cost": obj, "steps": 10},
                        "computation_cost": {"steps_executed": 10, "improved_steps": 2},
                        "step_cap_check": {"stopped_by_wall_clock": True},
                    })

    stats = s4d.compute_experiment_statistics(mock_records)
    assert stats["total_runs_analyzed"] == len(mock_records)
    assert len(stats["cells_analysis"]) > 0

    # Primary family (standard) Holm düzeltmeli p değerleri mevcut olmalı
    primary_cells = [c for c in stats["cells_analysis"] if c["budget_name"] == "standard"]
    for c in primary_cells:
        assert "adjusted_p_value" in c
        assert c["adjustment_method"].startswith("Holm-Bonferroni")
        assert c["verdict"] in s4d.ALLOWED_VERDICTS


def test_csv_export(tmp_path):
    """CSV dökümünün oluşturulması ve başlıklarının doğrulanması."""
    csv_file = tmp_path / "test.csv"
    rec = [{
        "run_key": "test_key",
        "execution_order": 1,
        "instance_id": "test_inst",
        "scale_tier": "ctl_n60_low",
        "n": 60,
        "band": "LOW",
        "seed": 20261200,
        "solver": "cp_sat",
        "budget_name": "tight",
        "wall_budget": 3.0,
        "replicate_index": 0,
        "is_timing_replicate": False,
        "status": "OPTIMAL",
        "validation_status": "VALID",
        "is_success": True,
        "objective": 50.0,
        "initial_objective": 100.0,
        "cost_at_wall": {"used_time": 0.5},
        "proc_wall": 0.6,
        "solve_seconds": 0.5,
        "computation_cost": {"steps_executed": 0, "improved_steps": 0},
        "step_cap_check": {"stopped_by_wall_clock": True},
        "initial_assignment_sha256": "abc",
        "neighborhood_trace_sha256": "def",
    }]
    s4d.export_results_to_csv(rec, csv_file)
    assert csv_file.exists()
    content = csv_file.read_text(encoding="utf-8")
    assert "run_key,execution_order" in content
    assert "test_key" in content


def test_no_claims_note():
    """Kuantum avantajı / üretim hazırlığı iddiası bulunmama notunun varlığı."""
    assert "kuantum avantajı" in s4d.NO_ADVANTAGE_NOTE.lower()
    assert "simülatör" in s4d.NO_ADVANTAGE_NOTE.lower()
