"""P6/S5/S2-d (Issue #203) — iki koşuluk smoke yürütücüsü: ağsız, çözücüsüz, deterministik testler.

Gerçek Uvicorn/çözücü/soket/alt-süreç açılmaz; autouse fixture bunları engeller ve doğrular.
"""

from __future__ import annotations

import copy
import hashlib
import json
import socket
import subprocess
import urllib.request
from pathlib import Path

import pytest

import scripts.run_p6_s5_s2_two_run_smoke as smoke
from scripts import run_p6_s5_cpsat_lns_108 as r108
from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID as LNS, CP_SAT_SOLVER_ID as CPSAT
from qit_solver.p6_s5_generator import make_cra_two_axis_problem

REPO = Path(__file__).resolve().parents[1]
APPROVAL_ENV = {smoke.SMOKE_ENV_VAR: smoke.SMOKE_ENV_VALUE}


@pytest.fixture(autouse=True)
def _no_real_io(monkeypatch):
    calls = {"n": 0}

    def _blocked(*a, **k):
        calls["n"] += 1
        raise AssertionError("Ağ/süreç erişimi yasak (NO_REAL_HTTP / NO_UVICORN / NO_REAL_SOLVER)")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    monkeypatch.setattr(subprocess, "Popen", _blocked)
    monkeypatch.setattr(subprocess, "run", _blocked)

    def _no_108(*a, **k):
        raise AssertionError("run_108_benchmark smoke için çağrılamaz")

    monkeypatch.setattr(r108, "run_108_benchmark", _no_108)
    yield
    assert calls["n"] == 0


def ok_body(solver, status="OPTIMAL", proof="PROVEN_OPTIMAL", cost=201.0, val="VALID", wall=0.5):
    return {"validation_status": val, "solver_status": status, "objective_value": cost,
            "evidence": {"proof_status": proof, "solver_wall_seconds": wall}}


class Recorder:
    """Sahte HTTP: çözücü sırasına göre senaryo döndürür, çağrıları sayar."""

    def __init__(self, scenarios):
        self.scenarios = scenarios
        self.payloads = []

    def __call__(self, url, payload, timeout):
        self.payloads.append((url, payload, timeout))
        return self.scenarios[payload["solver"]]


GOOD = {
    CPSAT: (200, ok_body(CPSAT), 3.0, False, None),
    LNS: (200, ok_body(LNS, "FEASIBLE", "NONE"), 3.0, False, None),
}


def run_mock(scenarios):
    rec = Recorder(scenarios)
    res = smoke.run_two_run_smoke(mock=True, http_post_fn=rec, run_id="t1")
    return res, rec


# --- Sabit çift / tohum / SHA ------------------------------------------------
def test_fixed_pair_seed_and_sha():
    plan = smoke.build_smoke_plan()
    assert [p["solver"] for p in plan] == [CPSAT, LNS]
    assert all(p["n_tasks"] == 20 and p["difficulty_profile"] == "balanced" and p["instance_seed"] == 101
               and p["solver_seed"] == 42 and p["problem_sha256"] == smoke.GOLDEN_PROBLEM_SHA256 for p in plan)
    res, rec = run_mock(GOOD)
    shas = {json.dumps(p["problem"], sort_keys=True) for _, p, _ in rec.payloads}
    assert len(shas) == 1  # karşılıklı aynı instance baytları
    assert all(p["problem"]["sha256"] == smoke.GOLDEN_PROBLEM_SHA256 for _, p, _ in rec.payloads)
    assert res["status"] == "MOCK_PASS" and res["evidence_class"] == smoke.MOCK_EVIDENCE


def test_payload_seed_and_budget_fixed():
    _, rec = run_mock(GOOD)
    cp, lns = rec.payloads[0][1], rec.payloads[1][1]
    assert cp["cp_sat"] == {"time_limit": 5.0, "random_seed": 42}
    assert lns["adaptive_lns"]["seed"] == 42 and lns["adaptive_lns"]["time_limit"] == 5.0
    assert rec.payloads[0][2] == 15.0  # socket timeout = bütçe + pay


def test_golden_sha_mismatch_blocks_before_any_request(monkeypatch):
    bad = make_cra_two_axis_problem(20, "balanced", 102)
    monkeypatch.setattr(smoke, "make_cra_two_axis_problem", lambda **k: bad)
    rec = Recorder(GOOD)
    with pytest.raises(smoke.SmokeGateError):
        smoke.run_two_run_smoke(mock=True, http_post_fn=rec)
    assert rec.payloads == []


def test_payload_tamper_detected():
    problem = smoke.build_smoke_problem()
    golden = json.dumps(problem, sort_keys=True).encode()
    payload = smoke.build_smoke_payload(problem, CPSAT)
    tampered = copy.deepcopy(payload)
    tampered["cp_sat"]["random_seed"] = 43
    with pytest.raises(smoke.SmokeGateError):
        smoke._validate_payload(tampered, CPSAT, golden)
    with pytest.raises(smoke.SmokeGateError):
        smoke.build_smoke_payload(problem, "qaoa")


# --- En fazla 2 istek --------------------------------------------------------
def test_never_more_than_two_requests():
    res, rec = run_mock(GOOD)
    assert len(rec.payloads) == 2 == res["requests_sent"]
    budget = smoke._RequestBudget(rec)
    budget("u", {"solver": CPSAT}, 1.0)
    budget("u", {"solver": LNS}, 1.0)
    with pytest.raises(smoke.SmokeGateError):
        budget("u", {"solver": LNS}, 1.0)


def test_no_retry_on_failure():
    bad = {**GOOD, CPSAT: (500, {"error": {"code": "INTERNAL"}}, 3.0, False, "INTERNAL")}
    res, rec = run_mock(bad)
    assert len(rec.payloads) == 1


# --- CP-SAT FEASIBLE vs OPTIMAL ---------------------------------------------
def test_cpsat_optimal_vs_feasible_classes():
    res, _ = run_mock(GOOD)
    r = res["records"][0]
    assert (r["result_class"], r["optimality_proven"]) == ("PROVEN_OPTIMAL_RESULT", True)
    feas = {**GOOD, CPSAT: (200, ok_body(CPSAT, "FEASIBLE", "NONE", 205.0), 3.0, False, None)}
    res, _ = run_mock(feas)
    r = res["records"][0]
    assert r["smoke_result"] == "PASS" and r["result_class"] == "FEASIBLE_RESULT" and r["optimality_proven"] is False
    assert res["records"][1]["smoke_result"] == "PASS"


@pytest.mark.parametrize("status,proof", [("OPTIMAL", "NONE"), ("FEASIBLE", "PROVEN_OPTIMAL")])
def test_cpsat_inconsistent_proof_fails(status, proof):
    res, rec = run_mock({**GOOD, CPSAT: (200, ok_body(CPSAT, status, proof), 3.0, False, None)})
    assert res["records"][0]["result_class"] == "INCONSISTENT_PROOF"
    assert len(rec.payloads) == 1


# --- LNS anti-elevation ------------------------------------------------------
def test_lns_proven_optimal_is_anti_elevation_violation():
    res, _ = run_mock({**GOOD, LNS: (200, ok_body(LNS, "OPTIMAL", "PROVEN_OPTIMAL"), 3.0, False, None)})
    r = res["records"][1]
    assert r["smoke_result"] == "FAIL" and r["result_class"] == "ANTI_ELEVATION_VIOLATION"
    assert r["proof_status"] == "NONE" and res["status"] == "MOCK_FAIL"


# --- Birinci hata -> ikinci bloklanır ---------------------------------------
def test_first_failure_blocks_second():
    res, rec = run_mock({**GOOD, CPSAT: (200, ok_body(CPSAT, val="INVALID"), 3.0, False, None)})
    assert res["records"][0]["result_class"] == "INVALID_RESULT"
    second = res["records"][1]
    assert second["smoke_result"] == "NOT_RUN" and second["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"
    assert [p["solver"] for _, p, _ in rec.payloads] == [CPSAT]


# --- Her HTTP hata türü ------------------------------------------------------
@pytest.mark.parametrize("resp,expected", [
    ((422, {"error": {"code": "UNPROCESSABLE"}}, 1.0, False, "UNPROCESSABLE"), "HTTP_422"),
    ((500, {"error": {"code": "X"}}, 1.0, False, "X"), "HTTP_500"),
    ((503, {}, 1.0, False, None), "HTTP_503"),
    ((504, {"error": {"code": "SOLVER_TIMEOUT"}}, 1.0, True, "SOLVER_TIMEOUT"), "TIMEOUT"),
    ((502, {"error": {"code": "MALFORMED_RESPONSE"}}, 1.0, False, "MALFORMED_RESPONSE"), "MALFORMED_RESPONSE"),
    ((500, {"error": {"code": "CONNECTION_ERROR"}}, 1.0, False, "CONNECTION_ERROR"), "SERVER_CRASH_OR_CONNECTION_ERROR"),
    ((500, {"error": {"code": "MemoryError"}}, 1.0, False, "MemoryError"), "MEMORY_PRESSURE"),
    ((200, {"validation_status": "VALID", "solver_status": "OPTIMAL", "evidence": {}}, 1.0, False, None), "MISSING_OR_INVALID_COST"),
])
def test_http_failure_kinds_fail_closed(resp, expected):
    res, rec = run_mock({**GOOD, CPSAT: resp})
    assert res["records"][0]["smoke_result"] == "FAIL"
    assert res["records"][0]["result_class"] == expected
    assert res["records"][1]["smoke_result"] == "NOT_RUN" and len(rec.payloads) == 1


def test_client_exception_fails_closed():
    def boom(*a):
        raise OSError("reset")
    res = smoke.run_two_run_smoke(mock=True, http_post_fn=boom)
    assert res["records"][0]["result_class"] == "SERVER_CRASH_OR_CONNECTION_ERROR"


# --- Yetkilendirme kapısı ----------------------------------------------------
def test_real_path_blocked_without_approval(monkeypatch):
    def fail(*a, **k):
        raise AssertionError("Yetkisiz gerçek yolda sunucu/HTTP açıldı")
    monkeypatch.setattr(r108, "start_isolated_uvicorn_server", fail)
    monkeypatch.setattr(r108, "http_post_solve_request", fail)
    for kwargs in (
        {},
        {"authorize_smoke": True, "confirm_smoke_run": True, "env": {}},
        {"authorize_smoke": True, "env": APPROVAL_ENV},
        {"confirm_smoke_run": True, "env": APPROVAL_ENV},
        {"authorize_smoke": True, "confirm_smoke_run": True, "env": {smoke.SMOKE_ENV_VAR: "1"}},
    ):
        with pytest.raises(smoke.SmokeAuthorizationError):
            smoke.run_two_run_smoke(mock=False, **kwargs)


def test_108_permissions_do_not_open_smoke_gate():
    legacy_env = {"QIT_ALLOW_REAL_EXPERIMENT_P6_S5_S2": "1", "QIT_ALLOW_REAL_EXPERIMENT": "1"}
    with pytest.raises(smoke.SmokeAuthorizationError):
        smoke.run_two_run_smoke(mock=False, authorize_smoke=True, confirm_smoke_run=True, env=legacy_env)
    with pytest.raises(smoke.SmokeAuthorizationError):
        smoke.check_smoke_authorization(True, True, legacy_env)


def test_dirty_git_tree_blocks_even_with_approval():
    with pytest.raises(smoke.SmokeGateError):
        smoke.run_two_run_smoke(mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
                                git_status_runner=lambda: " M foo.py\n")


# --- Gerçek yol (tamamen enjekte; ağ yok) ------------------------------------
class _Ctx:
    def __init__(self, url):
        self.url = url

    def __enter__(self):
        return self.url

    def __exit__(self, *a):
        return False


def test_real_path_with_injected_server_and_http_yields_real_evidence_label():
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"), http_post_fn=rec)
    # Enjekte kaynak yalnız kod yolunu sınar; bu testler gerçek ağ kanıtı DEĞİLDİR.
    assert res["status"] == "PASS" and res["requests_sent"] == 2
    assert res["records"][0]["real_uvicorn_latency_ms"] == 3.0
    assert res["records"][0]["solver_wall_seconds"] == 0.5  # RTT'den ayrı alan
    assert res["records"][0]["memory_usage"] == "NOT_MEASURED"


def test_startup_failure_rlimit_fail_closed_blocks_everything():
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", server_ctx_factory=lambda: _Ctx(None), http_post_fn=rec)
    assert rec.payloads == [] and res["status"] == "FAIL"
    assert res["records"][0]["result_class"] == "SERVER_STARTUP_FAILED"
    assert res["records"][1]["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"


def test_rlimit_setter_failure_is_fail_closed_no_server(monkeypatch):
    """S2B-03/G3: RLIMIT uygulanamazsa (preexec hatası) sunucu yok -> base_url None -> koşu bloklanır."""
    def fake_popen(cmd, preexec_fn=None, **kw):
        preexec_fn()  # gerçek süreç açılmaz; setter hatası Popen hatasını taklit eder
        raise AssertionError("ulaşılmamalı")

    def bad_setter():
        raise RuntimeError("RLIMIT_AS uygulanamadı")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with r108.start_isolated_uvicorn_server(rlimit_setter=bad_setter) as url:
        assert url is None
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, git_status_runner=lambda: "",
        server_ctx_factory=lambda: r108.start_isolated_uvicorn_server(rlimit_setter=bad_setter), http_post_fn=rec)
    assert rec.payloads == [] and res["records"][0]["result_class"] == "SERVER_STARTUP_FAILED"


def test_non_loopback_url_rejected():
    with pytest.raises(smoke.SmokeGateError):
        smoke.run_two_run_smoke(
            mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
            git_status_runner=lambda: "", server_ctx_factory=lambda: _Ctx("http://10.0.0.5:80"),
            http_post_fn=Recorder(GOOD))


# --- Rapor / pointer yalıtımı -----------------------------------------------
def _real_pass_result(run_id="r1"):
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, run_id=run_id,
        git_status_runner=lambda: "", server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"),
        http_post_fn=Recorder(GOOD))
    return res


def test_report_isolation_and_pointer(tmp_path):
    out = tmp_path / "reports" / "smoke"
    info = smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    assert info["pointer_written"]
    names = {p.name for p in (out / "runs" / "r1").iterdir()}
    assert names == {smoke.PACKAGE_MANIFEST, *(f"{smoke.SMOKE_FILE_STEM}{e}" for e in smoke.SMOKE_EXTS)}
    assert not (names & smoke.FORBIDDEN_108_NAMES)
    assert not (out / "current_108_manifest.json").exists()
    pkg = smoke.resolve_smoke_package(out)
    assert pkg["pointer"]["evidence_class"] == smoke.REAL_EVIDENCE


def test_output_dir_must_be_smoke_dir(tmp_path):
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(_real_pass_result(), tmp_path / "reports", "r1")
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(_real_pass_result(), REPO / "reports", "r1")


def test_failure_does_not_update_pointer(tmp_path):
    out = tmp_path / "smoke"
    smoke.save_smoke_reports(_real_pass_result("good"), out, "good")
    ptr = (out / smoke.SMOKE_POINTER).read_bytes()
    fail = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, run_id="bad",
        git_status_runner=lambda: "", server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"),
        http_post_fn=Recorder({**GOOD, CPSAT: (500, {}, 1.0, False, "X")}))
    info = smoke.save_smoke_reports(fail, out, "bad")
    assert info["pointer_written"] is False
    assert (out / smoke.SMOKE_POINTER).read_bytes() == ptr
    assert (out / "runs" / "bad").is_dir()


def test_run_id_collision_and_invalid(tmp_path):
    out = tmp_path / "smoke"
    smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    for bad in ("../x", "a/b", "", "a b"):
        with pytest.raises(smoke.SmokeGateError):
            smoke.save_smoke_reports(_real_pass_result(), out, bad)


def test_mock_never_touches_real_pointer_and_is_rejected_as_real(tmp_path):
    out = tmp_path / "smoke"
    res, _ = run_mock(GOOD)
    smoke.save_smoke_reports(res, out, "m1")
    assert (out / smoke.SMOKE_MOCK_POINTER).exists() and not (out / smoke.SMOKE_POINTER).exists()
    with pytest.raises(FileNotFoundError):
        smoke.resolve_smoke_package(out)
    # mock işaretçi gerçek işaretçi adına kopyalansa bile reddedilir
    (out / smoke.SMOKE_POINTER).write_bytes((out / smoke.SMOKE_MOCK_POINTER).read_bytes())
    with pytest.raises(smoke.SmokePackageError, match="Mock"):
        smoke.resolve_smoke_package(out)
    assert smoke.resolve_smoke_package(out, allow_mock=True)["pointer"]["status"] == "MOCK_PASS"


# --- Okuyucu fail-closed ----------------------------------------------------
def _fresh(tmp_path):
    out = tmp_path / "smoke"
    smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    return out, out / "runs" / "r1"


def _edit_pointer(out, fn):
    p = out / smoke.SMOKE_POINTER
    d = json.loads(p.read_text())
    fn(d)
    p.write_text(json.dumps(d))


@pytest.mark.parametrize("mut", [
    lambda d: d.pop("manifest_sha256"),
    lambda d: d.__setitem__("manifest_sha256", ""),
    lambda d: d.__setitem__("manifest_sha256", "abc"),
    lambda d: d.__setitem__("manifest_sha256", "0" * 64),
])
def test_manifest_sha_mandatory(tmp_path, mut):
    out, _ = _fresh(tmp_path)
    _edit_pointer(out, mut)
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)


def test_missing_extra_size_and_sha_mismatch(tmp_path):
    out, run = _fresh(tmp_path)
    json_f = run / f"{smoke.SMOKE_FILE_STEM}.json"
    orig = json_f.read_bytes()
    (run / "extra.txt").write_text("x")
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)
    (run / "extra.txt").unlink()
    json_f.write_bytes(orig + b" ")  # boyut + SHA değişir
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)
    json_f.write_bytes(bytes([orig[0] ^ 1]) + orig[1:])  # aynı boyut, farklı SHA
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)
    json_f.write_bytes(orig)
    smoke.resolve_smoke_package(out)
    json_f.unlink()
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)


def test_size_only_mismatch_and_two_files_pointer(tmp_path):
    out, _ = _fresh(tmp_path)
    def size(d):
        k = next(iter(d["files"]))
        d["files"][k]["size_bytes"] += 1
    _edit_pointer(out, size)
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)
    out2, _ = _fresh(tmp_path / "b")
    _edit_pointer(out2, lambda d: d["files"].pop(next(iter(d["files"]))))
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out2)


def test_provenance_fake_vs_real_in_manifest(tmp_path):
    out, run = _fresh(tmp_path)
    _edit_pointer(out, lambda d: d.__setitem__("evidence_class", "REAL_NETWORK_FAILURE"))
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)


# --- CLI / 108 koruma / golden ---------------------------------------------
def test_cli_help_dry_run_mock_start_nothing(capsys):
    assert smoke.main(["--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["executed"] is False and len(out["plan"]) == 2 and "PREPARED_NOT_EXECUTED" in out["status"]
    assert smoke.main(["--mock"]) == 0
    with pytest.raises(SystemExit):
        smoke.main(["--help"])


def test_cli_real_without_approval_exits_blocked(capsys):
    assert smoke.main([]) == 2
    assert smoke.main(["--authorize-smoke", "--confirm-smoke-run"]) in (2,)  # env yok (ortam değişkeni ayarlı değil)


def test_108_module_and_goldens_untouched():
    plan = r108.build_108_experiment_plan()
    assert plan["total_runs"] == 108
    assert plan["instances"][smoke.SMOKE_PROBLEM_ID]["sha256"] == smoke.GOLDEN_PROBLEM_SHA256
    for n, sha in (("balanced", "14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02"),):
        assert make_cra_two_axis_problem(20, n, 102)["sha256"] == sha
    assert make_cra_two_axis_problem(20, "tight_constrained", 101)["sha256"] == \
        "d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744"
    assert make_cra_two_axis_problem(20, "tight_constrained", 102)["sha256"] == \
        "698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9"
    import ast
    tree = ast.parse(Path(smoke.__file__).read_text())
    called = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)
              for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert "run_108_benchmark" not in called and "save_108_reports" not in called
    assert (REPO / "docs/reports/P6_S5_S1_GENERATOR_SMOKE_REPORT.md").exists()
