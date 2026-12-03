"""#335 gerçek sonuç paketi: bütünlük, manipülasyon kontrolü ve ön kayıtlı birincil analizin yeniden üretimi.

Bu test çözücü veya ağ çalıştırmaz; yalnız depodaki kanıt dosyasını okur.
108 koşucusunun `validate_108_matrix_integrity` kapısı 101–103 örnek tohumlarına
sabit olduğundan, yapısal denetim burada 104–106 için ayrıca yapılır.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import pytest

from scripts.analyze_p6_s5_s2_108_primary import analyze
from scripts.run_p6_s5_335_lns_wall_binding import (
    FROZEN_INSTANCE_SHA256,
    INSTANCE_SEEDS_335,
    summarize_wall_binding,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_ID = "run_1796285199718_687855"
PACKAGE = REPO_ROOT / "reports" / "p6_s5_335" / RUN_ID / "p6_s5_335_benchmark.json"
PACKAGE_SHA256 = "6c8f408411ef0cda57f95a9c35ce0e3aec6876a2d5d7edb7655ed0d8d3657711"
SEAL_SHA = "0b682265b01240a13179759b1faef7942433b08a"
LNS = "adaptive_lns_matched"


@pytest.fixture(scope="module")
def result():
    return json.loads(PACKAGE.read_text(encoding="utf-8"))


def test_package_bytes_are_pinned():
    assert hashlib.sha256(PACKAGE.read_bytes()).hexdigest() == PACKAGE_SHA256


def test_provenance_matches_seal(result):
    meta = result["metadata"]
    assert meta["run_id"] == RUN_ID
    assert meta["status"] == "COMPLETED"
    assert meta["evidence_class"] == "REAL_NETWORK_EVIDENCE"
    assert meta["evidence_provenance"] == "REAL_UVICORN_HTTP"
    assert meta["is_mock"] is False
    assert meta["execution_order"] == "COUNTERBALANCED_BY_SOLVER_SEED"
    assert meta["provenance"]["git_head_sha"] == SEAL_SHA
    assert meta["provenance"]["git_worktree_clean"] is True
    assert meta["lns_config"] == {
        "budget": 1000000,
        "mode": "adaptive_k4_k6",
        "policy": "high_cost_priority",
        "time_limit": 5.0,
    }


def test_structure_108_unique_runs_on_frozen_instances(result):
    records = result["records"]
    expected = set(
        itertools.product(
            (20, 40, 60),
            ("balanced", "tight_constrained", "heterogeneous_bottleneck"),
            INSTANCE_SEEDS_335,
            (42, 52),
            ("cp_sat", LNS),
        )
    )
    got = [
        (r["n_tasks"], r["difficulty_profile"], r["instance_seed"], r["solver_seed"], r["solver"])
        for r in records
    ]
    assert len(got) == 108 and set(got) == expected
    assert {pid: m["sha256"] for pid, m in result["metadata"]["instances"].items()} == FROZEN_INSTANCE_SHA256
    for r in records:
        assert r["instance_sha256"] == FROZEN_INSTANCE_SHA256[r["problem_id"]]
        assert r["status_code"] == 200
        assert r["validation_status"] == "VALID"
        assert r["timed_out"] is False


def test_manipulation_check_and_anti_elevation(result):
    records = result["records"]
    summary = summarize_wall_binding(records)
    assert summary == result["metadata"]["wall_binding"]
    assert summary["wall_binding_holds"] is True
    assert summary["step_budget_runs"] == 0
    assert summary["stop_reason_counts"] == {"CONSERVATIVE_GUARD": 54}
    lns = [r for r in records if r["solver"] == LNS]
    assert all(r["proof_status"] == "NONE" for r in lns)
    assert all(r["lns_stop_reason"] == "NOT_APPLICABLE" for r in records if r["solver"] == "cp_sat")


def test_preregistered_primary_analysis_reproduces(result):
    out = analyze(result)
    assert out["units"] == 27 and out["excluded"] == []
    assert out["nonzero_gap_count"] == 14
    assert out["mean_gap"] == pytest.approx(0.074282, abs=1e-6)
    assert out["ci95"][0] == pytest.approx(0.014399, abs=1e-6)
    assert out["ci95"][1] == pytest.approx(0.150837, abs=1e-6)
    assert out["verdict"] == "NOT_SUPPORTED"
