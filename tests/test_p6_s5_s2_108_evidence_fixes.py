"""
QIT P6/S5/S2 — 108 koşuluk yürütücü için koşu öncesi kanıt düzeltmeleri (Issue #197, B1–B4).

Ön kayıtlı protokol: docs/reports/P6_S5_S2_108_RUN_PROTOCOL.md §7.

- B1: Bütünlük kapısından geçemeyen gerçek koşu atılmaz; kanonik dosyalardan ayrı,
  değiştirilemez bir başarısızlık paketine yazılır.
- B2: Yürütme yolunda kod / ortam / donanım kökeni metadata'ya eklenir.
- B3: Gerçek koşuda çözücü sırası çözücü tohumuna göre dengelenir (isteğe bağlı parametre).
- B4: Uvicorn açılış tanılaması (sınırlı stderr kuyruğu, çıkış kodu) kaydedilir.

Bu test paketi hiçbir gerçek çözücü, Uvicorn sunucusu veya ağ isteği ÇALIŞTIRMAZ.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List
import urllib.request

import pytest

from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID, CP_SAT_SOLVER_ID
from qit_solver.p6_s5_generator import P6_S5_S2_SOLVER_SEEDS
import scripts.run_p6_s5_cpsat_lns_108 as runner_mod
from scripts.run_p6_s5_cpsat_lns_108 import (
    CANONICAL_CURRENT_MANIFEST,
    CANONICAL_REAL_CSV,
    CANONICAL_REAL_JSON,
    CANONICAL_REAL_MD,
    EXECUTION_ORDER_COUNTERBALANCED,
    EXECUTION_ORDER_PLAN,
    FAILED_RUNS_DIRNAME,
    FAILURE_PACKAGE_CSV,
    FAILURE_PACKAGE_JSON,
    FAILURE_PACKAGE_MD,
    REAL_NETWORK_FAILURE_CLASS,
    STARTUP_STDERR_TAIL_BYTES,
    build_108_experiment_plan,
    build_execution_order,
    collect_run_provenance,
    run_108_benchmark,
    save_108_failure_package,
    start_isolated_uvicorn_server,
    validate_108_matrix_integrity,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

STUB_PROVENANCE = {"git_head_sha": "0" * 40, "started_at_utc": "2026-12-02T00:00:00Z"}


def _fake_http_post_factory(calls: List[Dict[str, Any]], fail_on_call: int = 0):
    """Sentetik HTTP yanıtı üretir; çağrı sırasını `calls` listesine yazar."""

    def _post(url: str, payload: Dict[str, Any], timeout: float):
        calls.append({"solver": payload["solver"], "n": len(payload["problem"]["tasks"])})
        if fail_on_call and len(calls) == fail_on_call:
            # Enjekte yolda parse_solve_response gecikmeyi round() ile işler; sayısal değer verilir.
            return 504, {}, 15000.0, True, "TIMEOUT"
        n = len(payload["problem"]["tasks"])
        if payload["solver"] == CP_SAT_SOLVER_ID:
            body = {
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": 500.0 + n,
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.02},
            }
        else:
            body = {
                "validation_status": "VALID",
                "solver_status": "FEASIBLE",
                "objective_value": 500.0 + n,
                "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.04},
            }
        return 200, body, 25.0, False, None

    return _post


def _run_injected(**kwargs) -> Dict[str, Any]:
    calls: List[Dict[str, Any]] = kwargs.pop("calls", [])
    fail_on_call = kwargs.pop("fail_on_call", 0)
    return run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        server_url="http://127.0.0.1:8000",
        http_post_fn=_fake_http_post_factory(calls, fail_on_call),
        provenance_fn=kwargs.pop("provenance_fn", lambda: dict(STUB_PROVENANCE)),
        **kwargs,
    )


def _as_real_failure(result: Dict[str, Any]) -> Dict[str, Any]:
    """Enjekte koşu sonucunu, kapıdan geçemeyen gerçek koşu sonucu gibi işaretler."""
    result["metadata"]["is_mock"] = False
    result["metadata"]["status"] = "FAIL"
    result["metadata"]["evidence_class"] = REAL_NETWORK_FAILURE_CLASS
    return result


# ============================================================================
# B1 — Başarısız / kısmi gerçek koşu paketi
# ============================================================================

def test_b1_failure_package_keeps_all_108_records_and_manifest(tmp_path: Path):
    result = _as_real_failure(_run_injected(fail_on_call=3))
    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is False

    run_dir = save_108_failure_package(result, gate, tmp_path, run_id="b1_case")

    assert run_dir == tmp_path / FAILED_RUNS_DIRNAME / "run_b1_case"
    names = sorted(p.name for p in run_dir.iterdir())
    assert names == sorted([FAILURE_PACKAGE_JSON, FAILURE_PACKAGE_CSV, FAILURE_PACKAGE_MD, "manifest.json"])

    payload = json.loads((run_dir / FAILURE_PACKAGE_JSON).read_text(encoding="utf-8"))
    assert len(payload["records"]) == 108  # hiçbir kayıt atılmaz
    assert payload["integrity_gate"]["valid"] is False
    assert payload["integrity_gate"]["failed_count"] == gate["failed_count"]

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["package_kind"] == "FAILED_OR_PARTIAL_REAL_RUN"
    assert manifest["total_runs"] == 108
    for fname, meta in manifest["files"].items():
        data = (run_dir / fname).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        assert len(data) == meta["size_bytes"]

    csv_lines = (run_dir / FAILURE_PACKAGE_CSV).read_text(encoding="utf-8").strip().splitlines()
    assert len(csv_lines) == 109  # başlık + 108 kayıt


def test_b1_failure_package_never_touches_canonical_files(tmp_path: Path):
    canonical = {
        CANONICAL_REAL_JSON: b'{"golden": true}',
        CANONICAL_REAL_CSV: b"run_index\n1\n",
        CANONICAL_REAL_MD: b"# golden\n",
        CANONICAL_CURRENT_MANIFEST: b'{"run_id": "run_golden"}',
    }
    for name, data in canonical.items():
        (tmp_path / name).write_bytes(data)

    result = _as_real_failure(_run_injected(fail_on_call=1))
    gate = validate_108_matrix_integrity(result)
    save_108_failure_package(result, gate, tmp_path, run_id="no_touch")

    for name, data in canonical.items():
        assert (tmp_path / name).read_bytes() == data
    assert not (tmp_path / "runs").exists()


def test_b1_failure_package_rejects_mock_result(tmp_path: Path):
    result = _run_injected()  # enjekte HTTP -> is_mock=True
    gate = validate_108_matrix_integrity(result)
    with pytest.raises(ValueError, match="#197 B1"):
        save_108_failure_package(result, gate, tmp_path)
    assert not (tmp_path / FAILED_RUNS_DIRNAME).exists()


def test_b1_failure_package_is_immutable_and_rejects_bad_run_id(tmp_path: Path):
    result = _as_real_failure(_run_injected(fail_on_call=2))
    gate = validate_108_matrix_integrity(result)
    first = save_108_failure_package(result, gate, tmp_path, run_id="dup")
    before = (first / "manifest.json").read_bytes()

    with pytest.raises(FileExistsError):
        save_108_failure_package(result, gate, tmp_path, run_id="dup")
    assert (first / "manifest.json").read_bytes() == before

    for bad in ("../escape", "a/b", "x y"):
        with pytest.raises(ValueError, match="S2B-06"):
            save_108_failure_package(result, gate, tmp_path, run_id=bad)


def test_b1_main_writes_failure_package_and_returns_nonzero(monkeypatch, tmp_path: Path):
    failing = _as_real_failure(_run_injected(fail_on_call=3))
    monkeypatch.setattr(runner_mod, "run_108_benchmark", lambda *a, **k: failing)
    monkeypatch.setenv("QIT_ALLOW_REAL_EXPERIMENT_108", "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED")
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_p6_s5_cpsat_lns_108.py", "--authorize-run", "--confirm-real-run", "--output-dir", str(tmp_path)],
    )

    assert runner_mod.main() == 1

    packages = list((tmp_path / FAILED_RUNS_DIRNAME).iterdir())
    assert len(packages) == 1
    payload = json.loads((packages[0] / FAILURE_PACKAGE_JSON).read_text(encoding="utf-8"))
    assert len(payload["records"]) == 108
    for name in (CANONICAL_REAL_JSON, CANONICAL_REAL_CSV, CANONICAL_REAL_MD, CANONICAL_CURRENT_MANIFEST):
        assert not (tmp_path / name).exists()


# ============================================================================
# B2 — Köken bilgisi
# ============================================================================

def test_b2_collect_run_provenance_fields_and_git_head():
    prov = collect_run_provenance(REPO_ROOT)
    for key in (
        "git_head_sha",
        "git_worktree_clean",
        "git_dirty_paths",
        "python_version",
        "packages",
        "platform",
        "cpu_model",
        "cpu_count_logical",
        "mem_total_mib",
        "started_at_utc",
    ):
        assert key in prov

    expected_head = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
    ).stdout.strip()
    if expected_head:
        assert prov["git_head_sha"] == expected_head
        assert re.fullmatch(r"[0-9a-f]{40}", prov["git_head_sha"])
    assert set(prov["packages"]) >= {"ortools", "fastapi", "uvicorn"}
    assert prov["python_version"].count(".") == 2


def test_b2_unknown_when_repo_missing(tmp_path: Path):
    prov = collect_run_provenance(tmp_path / "no_repo_here")
    assert prov["git_head_sha"] == "UNKNOWN"
    assert prov["git_worktree_clean"] == "UNKNOWN"


def test_b2_execution_path_metadata_contains_provenance():
    result = _run_injected()
    meta = result["metadata"]
    assert meta["provenance"]["git_head_sha"] == STUB_PROVENANCE["git_head_sha"]
    assert "finished_at_utc" in meta["provenance"]
    assert meta["execution_order"] == EXECUTION_ORDER_PLAN
    assert meta["server_startup"] == "NOT_APPLICABLE_EXTERNAL_OR_INJECTED"


def test_b2_provenance_error_is_recorded_not_swallowed():
    def _boom():
        raise RuntimeError("kaynak okunamadı")

    result = _run_injected(provenance_fn=_boom)
    assert "RuntimeError" in result["metadata"]["provenance"]["collection_error"]
    assert len(result["records"]) == 108


def test_b2_mock_output_unchanged_without_provenance():
    result = run_108_benchmark(mock=True)
    meta = result["metadata"]
    assert "provenance" not in meta
    assert "execution_order" not in meta
    assert "server_startup" not in meta
    assert all("execution_position" not in r for r in result["records"])


# ============================================================================
# B3 — Çözücü sırası dengelemesi
# ============================================================================

def test_b3_plan_order_is_identity():
    matrix = build_108_experiment_plan()["matrix"]
    assert build_execution_order(matrix, counterbalance=False) == list(range(108))


def test_b3_counterbalanced_order_alternates_by_solver_seed():
    matrix = build_108_experiment_plan()["matrix"]
    order = build_execution_order(matrix, counterbalance=True)
    assert sorted(order) == list(range(108))

    first_seed, second_seed = P6_S5_S2_SOLVER_SEEDS[0], P6_S5_S2_SOLVER_SEEDS[1]
    for k in range(0, 108, 2):
        a, b = matrix[order[k]], matrix[order[k + 1]]
        assert (a["problem_id"], a["solver_seed"]) == (b["problem_id"], b["solver_seed"])
        if a["solver_seed"] == first_seed:
            assert (a["solver"], b["solver"]) == (CP_SAT_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID)
        else:
            assert a["solver_seed"] == second_seed
            assert (a["solver"], b["solver"]) == (ADAPTIVE_LNS_MATCHED_SOLVER_ID, CP_SAT_SOLVER_ID)

    scales = [matrix[i]["n_tasks"] for i in order]
    assert scales == sorted(scales)  # ölçek sırası korunur

    cpsat_first = sum(
        1 for k in range(0, 108, 2) if matrix[order[k]]["solver"] == CP_SAT_SOLVER_ID
    )
    assert cpsat_first == 27  # 54 eşleşmenin yarısı


def test_b3_counterbalanced_run_records_plan_order_and_positions():
    calls: List[Dict[str, Any]] = []
    result = _run_injected(calls=calls, counterbalance_order=True)

    assert result["metadata"]["execution_order"] == EXECUTION_ORDER_COUNTERBALANCED
    records = result["records"]
    assert [r["run_index"] for r in records] == list(range(1, 109))
    assert sorted(r["execution_position"] for r in records) == list(range(1, 109))

    matrix = build_108_experiment_plan()["matrix"]
    expected = [matrix[i]["solver"] for i in build_execution_order(matrix, counterbalance=True)]
    assert [c["solver"] for c in calls] == expected
    assert validate_108_matrix_integrity(result)["valid"] is True


def test_b3_counterbalanced_failure_still_blocks_scale():
    calls: List[Dict[str, Any]] = []
    # 4. çağrı: ilk problemin tohum-52 eşleşmesinde LNS'ten sonra koşan CP-SAT
    result = _run_injected(calls=calls, counterbalance_order=True, fail_on_call=4)
    assert len(calls) == 4
    records = result["records"]
    assert len(records) == 108
    blocked = [r for r in records if r.get("error_code") == "BLOCKED_BY_PREVIOUS_FAILURE"]
    assert len(blocked) == 104
    failed = [r for r in records if r.get("execution_position") == 4]
    assert len(failed) == 1 and failed[0]["solver"] == CP_SAT_SOLVER_ID


def test_b3_counterbalance_ignored_in_mock_mode():
    result = run_108_benchmark(mock=True, counterbalance_order=True)
    assert [r["run_index"] for r in result["records"]] == list(range(1, 109))
    assert "execution_order" not in result["metadata"]


def test_b3_main_requests_counterbalanced_order(monkeypatch, tmp_path: Path):
    captured: Dict[str, Any] = {}

    def _fake_run(*args, **kwargs):
        captured.update(kwargs)
        return _as_real_failure(_run_injected(fail_on_call=1))

    monkeypatch.setattr(runner_mod, "run_108_benchmark", _fake_run)
    monkeypatch.setenv("QIT_ALLOW_REAL_EXPERIMENT_108", "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED")
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_p6_s5_cpsat_lns_108.py", "--authorize-run", "--confirm-real-run", "--output-dir", str(tmp_path)],
    )
    runner_mod.main()
    assert captured.get("counterbalance_order") is True


# ============================================================================
# B4 — Uvicorn açılış tanılaması
# ============================================================================

class _FakeProc:
    def __init__(self, stderr_file, stderr_bytes: bytes, exit_code=None):
        if stderr_bytes:
            stderr_file.write(stderr_bytes)
            stderr_file.flush()
        self._exit_code = exit_code
        self.terminated = False

    def poll(self):
        return self._exit_code

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return self._exit_code or 0

    def kill(self):
        pass


def _patch_popen(monkeypatch, stderr_bytes: bytes, exit_code=None):
    holder: Dict[str, Any] = {}

    def _popen(*args, **kwargs):
        assert kwargs.get("stderr") is not subprocess.DEVNULL
        holder["proc"] = _FakeProc(kwargs["stderr"], stderr_bytes, exit_code)
        return holder["proc"]

    monkeypatch.setattr(subprocess, "Popen", _popen)
    return holder


def test_b4_early_crash_records_exit_code_and_stderr_tail(monkeypatch):
    _patch_popen(monkeypatch, b"MemoryError: failed to allocate\n", exit_code=1)
    diag: Dict[str, Any] = {}
    with start_isolated_uvicorn_server(port=18901, startup_timeout_sec=0.5, diagnostics_collector=diag) as url:
        assert url is None
    assert diag["early_crash"] is True
    assert diag["ready"] is False
    assert diag["timed_out"] is False
    assert diag["exit_code"] == 1
    assert "MemoryError" in diag["stderr_tail"]


def test_b4_stderr_tail_is_bounded(monkeypatch):
    big = b"x" * 10_000 + b"\nSON_SATIR_ISARETI"
    _patch_popen(monkeypatch, big, exit_code=1)
    diag: Dict[str, Any] = {}
    with start_isolated_uvicorn_server(port=18902, startup_timeout_sec=0.5, diagnostics_collector=diag):
        pass
    assert len(diag["stderr_tail"].encode("utf-8")) <= STARTUP_STDERR_TAIL_BYTES
    assert diag["stderr_tail"].endswith("SON_SATIR_ISARETI")


def test_b4_timeout_marked_and_ready_path_clean(monkeypatch):
    holder = _patch_popen(monkeypatch, b"", exit_code=None)
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(ConnectionRefusedError)
    )
    diag: Dict[str, Any] = {}
    with start_isolated_uvicorn_server(port=18903, startup_timeout_sec=0.2, diagnostics_collector=diag) as url:
        assert url is None
    assert diag["timed_out"] is True and diag["early_crash"] is False
    assert holder["proc"].terminated is True

    class _Ok:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    _patch_popen(monkeypatch, b"", exit_code=None)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Ok())
    diag_ok: Dict[str, Any] = {}
    with start_isolated_uvicorn_server(port=18904, startup_timeout_sec=1.0, diagnostics_collector=diag_ok) as url:
        assert url == "http://127.0.0.1:18904"
    assert diag_ok["ready"] is True
    assert diag_ok["stderr_tail"] == ""
    assert "stderr_tail_at_shutdown" in diag_ok


def test_b4_run_records_server_startup_diagnostics(monkeypatch):
    def _fake_server(*args, **kwargs):
        import contextlib

        collector = kwargs["diagnostics_collector"]

        @contextlib.contextmanager
        def _cm():
            collector.update({"ready": False, "early_crash": True, "exit_code": 1, "stderr_tail": "boom"})
            yield None

        return _cm()

    monkeypatch.setattr(runner_mod, "start_isolated_uvicorn_server", _fake_server)
    result = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        provenance_fn=lambda: dict(STUB_PROVENANCE),
    )
    meta = result["metadata"]
    assert meta["server_startup"]["early_crash"] is True
    assert meta["server_startup"]["stderr_tail"] == "boom"
    assert meta["status"] == "NOT_RUN"
    assert all(r["error_code"] == "UVICORN_STARTUP_FAILED" for r in result["records"])
