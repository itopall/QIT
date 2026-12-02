"""P6/S5/S2 108 koşu gerçek sonuç paketi: bütünlük ve ön kayıtlı birincil analizin yeniden üretimi.

Bu test çözücü veya ağ çalıştırmaz; yalnız depodaki kanıt dosyalarını okur.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_p6_s5_s2_108_primary import analyze
from scripts.run_p6_s5_cpsat_lns_108 import (
    REAL_NETWORK_EVIDENCE_CLASS,
    resolve_current_108_package,
    validate_108_matrix_integrity,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORTS = REPO_ROOT / "reports"
RUN_ID = "run_1796196896879_3250828"
CANONICAL_JSON = REPORTS / "p6_s5_s2_108_benchmark.json"


@pytest.fixture(scope="module")
def result():
    return json.loads(CANONICAL_JSON.read_text(encoding="utf-8"))


def test_package_resolves_and_matches_run_copy():
    pkg = resolve_current_108_package(REPORTS)
    assert pkg["run_id"] == RUN_ID
    assert pkg["status"] == "COMPLETED"
    assert pkg["evidence_class"] == REAL_NETWORK_EVIDENCE_CLASS
    run_dir = REPORTS / "runs" / RUN_ID
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    for name, meta in manifest["files"].items():
        data = (run_dir / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        assert (REPORTS / name).read_bytes() == data


def test_integrity_gate_and_provenance(result):
    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is True and gate["success_count"] == 108 and gate["failed_count"] == 0
    meta = result["metadata"]
    assert meta["is_mock"] is False
    assert meta["evidence_provenance"] == "REAL_UVICORN_HTTP"
    assert meta["execution_order"] == "COUNTERBALANCED_BY_SOLVER_SEED"
    assert meta["provenance"]["git_head_sha"] == "16f47fcc3a6fb4a69d3d1edd0888e0ad6955dc80"
    assert meta["provenance"]["git_worktree_clean"] is True
    assert all(
        r["proof_status"] == "NONE" for r in result["records"] if r["solver"] == "adaptive_lns_matched"
    )


def test_preregistered_primary_analysis_reproduces(result):
    out = analyze(result)
    assert out["units"] == 27 and out["excluded"] == []
    assert out["nonzero_gap_count"] == 15
    assert out["mean_gap"] == pytest.approx(0.072852, abs=1e-6)
    assert out["ci95"][0] == pytest.approx(0.022521, abs=1e-6)
    assert out["ci95"][1] == pytest.approx(0.133328, abs=1e-6)
    assert out["verdict"] == "NOT_SUPPORTED"
