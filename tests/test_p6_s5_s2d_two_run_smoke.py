"""P6/S5/S2-d (Issue #203) — iki koşuluk smoke yürütücüsü: ağsız, çözücüsüz, deterministik testler.

Gerçek Uvicorn/çözücü/soket/alt-süreç açılmaz; autouse fixture bunları engeller ve doğrular.
"""

from __future__ import annotations

import copy
import contextlib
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
HEAD = "a" * 40


@pytest.fixture
def trusted(monkeypatch):
    """Yalnız test: enjekte sahte taşıyıcıyı 'yetkili actual-socket' sayar (kod yolu testi; gerçek ağ DEĞİL)."""
    monkeypatch.setattr(smoke, "_transport_is_trusted", lambda *a: True)


@pytest.fixture
def root(tmp_path, monkeypatch):
    """REPO_ROOT'u tmp'ye yönlendirir; yazım kökü tmp/reports/smoke olur."""
    monkeypatch.setattr(smoke, "REPO_ROOT", tmp_path)
    r = tmp_path / "reports" / "smoke"
    r.mkdir(parents=True)
    return r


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


# --- optimum_claim kayıtlardan türetilir (#328) -----------------------------
def test_optimum_claim_reflects_proven_cpsat_only():
    res, _ = run_mock(GOOD)
    claim = res["optimum_claim"]
    assert claim.startswith(f"{CPSAT} PROVEN_OPTIMAL cost=201.0")
    assert "INSTANCE_ONLY" in claim and smoke.SMOKE_PROBLEM_ID in claim
    assert f"{LNS} PROVEN_OPTIMAL" not in claim


def test_optimum_claim_none_when_cpsat_feasible():
    feas = {**GOOD, CPSAT: (200, ok_body(CPSAT, "FEASIBLE", "NONE", 205.0), 3.0, False, None)}
    res, _ = run_mock(feas)
    assert res["optimum_claim"].startswith("none (")


def test_optimum_claim_ignores_lns_anti_elevation():
    res, _ = run_mock({**GOOD, LNS: (200, ok_body(LNS, "OPTIMAL", "PROVEN_OPTIMAL"), 3.0, False, None)})
    assert f"{LNS} PROVEN_OPTIMAL" not in res["optimum_claim"]


def test_optimum_claim_none_when_cpsat_invalid():
    bad = {**GOOD, CPSAT: (200, ok_body(CPSAT, val="INVALID"), 3.0, False, None)}
    res, _ = run_mock(bad)
    assert res["optimum_claim"].startswith("none (")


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
    monkeypatch.setattr(smoke, "start_isolated_smoke_uvicorn_server", fail)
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
                                git_status_runner=lambda: " M foo.py\n", expected_head_sha=HEAD, git_head_runner=lambda: HEAD)


# --- Gerçek yol (tamamen enjekte; ağ yok) ------------------------------------
class _Ctx:
    def __init__(self, url):
        self.url = url

    def __enter__(self):
        return self.url

    def __exit__(self, *a):
        return False


def test_real_path_with_injected_server_and_http_yields_real_evidence_label(trusted):
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD, server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"), http_post_fn=rec)
    # Enjekte kaynak yalnız kod yolunu sınar; bu testler gerçek ağ kanıtı DEĞİLDİR.
    assert res["status"] == "PASS" and res["requests_sent"] == 2
    assert res["records"][0]["real_uvicorn_latency_ms"] == 3.0
    assert res["records"][0]["solver_wall_seconds"] == 0.5  # RTT'den ayrı alan
    assert res["records"][0]["memory_usage"] == "NOT_MEASURED"


def test_startup_failure_rlimit_fail_closed_blocks_everything(trusted):
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD, server_ctx_factory=lambda: _Ctx(None), http_post_fn=rec)
    assert rec.payloads == [] and res["status"] == "FAIL"
    assert res["records"][0]["result_class"] == "SERVER_STARTUP_FAILED"
    assert res["records"][1]["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"


def test_g3_worker_only_rlimit_no_uvicorn_preexec(monkeypatch):
    """#205 G3 pilot modeli: Uvicorn'a preexec RLIMIT_AS uygulanmaz; worker sınırı ortamdan
    bağımsız olarak açıkça 512 MiB yazılır. Popen başarısızsa sunucu yok -> koşu bloklanır."""
    captured = []

    def fake_popen(cmd, **kw):
        captured.append(kw)
        raise OSError("test: gerçek süreç açılmaz")

    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "1152")  # miras alınan değer ezilmeli
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with smoke.start_isolated_smoke_uvicorn_server(port=19993) as url:
        assert url is None
    assert len(captured) == 1
    kw = captured[0]
    assert kw.get("preexec_fn") is None
    assert kw["start_new_session"] is True
    assert kw["env"]["QIT_HTTP_SOLVER_MEMORY_MB"] == "512"
    assert kw["env"]["QIT_HTTP_SOLVER_MAX_ACTIVE"] == "1"

    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(port=19993), http_post_fn=rec)
    assert rec.payloads == [] and res["records"][0]["result_class"] == "SERVER_STARTUP_FAILED"


@pytest.mark.parametrize("rlimit_mib,worker_mb", [(1152, None), (1152, 1152), (512, 1152), (256, None)])
def test_g3_non_512_worker_limit_blocked_before_popen(monkeypatch, rlimit_mib, worker_mb):
    """#205 G3: worker sınırı 512 MiB değilse veya uyuşmazsa Popen hiç çağrılmadan fail-closed."""
    def fake_popen(cmd, **kw):
        raise AssertionError("Popen çağrılmamalı")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with pytest.raises(smoke.SmokeGateError):
        with smoke.start_isolated_smoke_uvicorn_server(
            port=19993, rlimit_as_bytes=rlimit_mib * 1024 * 1024, worker_memory_mb=worker_mb,
        ):
            pass


def test_non_loopback_url_rejected():
    with pytest.raises(smoke.SmokeGateError):
        smoke.run_two_run_smoke(
            mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
            git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD, server_ctx_factory=lambda: _Ctx("http://10.0.0.5:80"),
            http_post_fn=Recorder(GOOD))


# --- Rapor / pointer yalıtımı -----------------------------------------------
def _real_pass_result(run_id="r1"):
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, run_id=run_id,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD, server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"),
        http_post_fn=Recorder(GOOD))
    return res


def test_report_isolation_and_pointer(root, trusted):
    out = root / "run_a"
    info = smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    assert info["pointer_written"]
    names = {p.name for p in (out / "runs" / "r1").iterdir()}
    assert names == {smoke.PACKAGE_MANIFEST, *(f"{smoke.SMOKE_FILE_STEM}{e}" for e in smoke.SMOKE_EXTS)}
    assert not (names & smoke.FORBIDDEN_108_NAMES)
    assert not (out / "current_108_manifest.json").exists()
    pkg = smoke.resolve_smoke_package(out)
    assert pkg["pointer"]["evidence_class"] == smoke.REAL_EVIDENCE


def test_output_dir_must_be_real_subdir_of_reports_smoke(root, trusted, tmp_path):
    res = _real_pass_result()
    bad = [
        root,                                        # kökün kendisi
        root.parent,                                 # reports
        tmp_path / "reports",
        tmp_path / "smoke",                          # dış dizin (/tmp/smoke benzeri)
        tmp_path / "experiments" / "m3" / "smoke",
        tmp_path / "reports" / "smoke" / ".." / "smoke",
        root / ".." / ".." / "smoke" / "x",
        root / "m3",                                 # frozen
        root / "p6_s4",
    ]
    for d in bad:
        with pytest.raises(smoke.SmokeGateError):
            smoke.save_smoke_reports(res, d, "r1")
    assert not (tmp_path / "experiments").exists() and not (tmp_path / "smoke").exists()
    # symlink ile kaçış
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(res, root / "link", "r1")
    assert list(outside.iterdir()) == []
    # normal kabul
    assert smoke.save_smoke_reports(res, root / "p6_s5_s2d", "r1")["pointer_written"]


def test_real_repo_experiments_m3_smoke_rejected():
    with pytest.raises(smoke.SmokeGateError):
        smoke._guard_output_dir(REPO / "experiments" / "m3" / "smoke")
    with pytest.raises(smoke.SmokeGateError):
        smoke._guard_output_dir(REPO / "reports" / ".." / "smoke")
    with pytest.raises(smoke.SmokeGateError):
        smoke._guard_output_dir(REPO / "reports" / "smoke")
    assert smoke._guard_output_dir(REPO / "reports" / "smoke" / "p6_s5_s2d")


def test_failure_does_not_update_pointer(root, trusted):
    out = root / "run_a"
    smoke.save_smoke_reports(_real_pass_result("good"), out, "good")
    ptr = (out / smoke.SMOKE_POINTER).read_bytes()
    fail = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV, run_id="bad",
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD, server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"),
        http_post_fn=Recorder({**GOOD, CPSAT: (500, {}, 1.0, False, "X")}))
    info = smoke.save_smoke_reports(fail, out, "bad")
    assert info["pointer_written"] is False
    assert (out / smoke.SMOKE_POINTER).read_bytes() == ptr
    assert (out / "runs" / "bad").is_dir()


def test_run_id_collision_and_invalid(root, trusted):
    out = root / "run_a"
    smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(_real_pass_result(), out, "r1")
    for bad in ("../x", "a/b", "", "a b"):
        with pytest.raises(smoke.SmokeGateError):
            smoke.save_smoke_reports(_real_pass_result(), out, bad)


def test_mock_never_touches_real_pointer_and_is_rejected_as_real(root, trusted):
    out = root / "run_a"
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
def _fresh(root, name="run_a"):
    out = root / name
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
def test_manifest_sha_mandatory(root, trusted, mut):
    out, _ = _fresh(root)
    _edit_pointer(out, mut)
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)


def test_missing_extra_size_and_sha_mismatch(root, trusted):
    out, run = _fresh(root)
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


def test_size_only_mismatch_and_two_files_pointer(root, trusted):
    out, _ = _fresh(root)
    def size(d):
        k = next(iter(d["files"]))
        d["files"][k]["size_bytes"] += 1
    _edit_pointer(out, size)
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out)
    out2, _ = _fresh(root, "run_b")
    _edit_pointer(out2, lambda d: d["files"].pop(next(iter(d["files"]))))
    with pytest.raises(smoke.SmokePackageError):
        smoke.resolve_smoke_package(out2)


def test_provenance_fake_vs_real_in_manifest(root, trusted):
    out, run = _fresh(root)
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


# =============================================================================
# PR #204 inceleme düzeltmeleri (S2D-01..04) — yalnız deterministik mock; gerçek ağ YOK
# =============================================================================
def _real_argv(*extra):
    return ["--authorize-smoke", "--confirm-smoke-run", "--expected-head-sha", HEAD, *extra]


@pytest.fixture
def cli_real(root, trusted, monkeypatch):
    """CLI gerçek yolu: ortam izni + sahte taşıyıcı (start_isolated_smoke_uvicorn_server yerine) + sahte git; ağ/süreç yok."""
    monkeypatch.setenv(smoke.SMOKE_ENV_VAR, smoke.SMOKE_ENV_VALUE)
    monkeypatch.setattr(smoke, "start_isolated_smoke_uvicorn_server", lambda **k: _Ctx("http://127.0.0.1:9"))
    monkeypatch.setattr(r108, "http_post_solve_request", Recorder(GOOD))
    monkeypatch.setattr(smoke, "check_clean_git_tree", lambda *a, **k: HEAD)
    return root


# --- S2D-01: kanıt kaydı zorunlu --------------------------------------------
def test_s2d01_real_cli_without_run_id_autogenerates_and_saves(cli_real, capsys):
    out = cli_real / "p6_s5_s2d"
    assert smoke.main(_real_argv("--output-dir", str(out))) == 0
    rid = json.loads(capsys.readouterr().out)["run_id"]
    assert smoke.RUN_ID_REGEX.match(rid)
    assert (out / "runs" / rid / smoke.PACKAGE_MANIFEST).exists()
    pkg = smoke.resolve_smoke_package(out)
    assert pkg["pointer"]["evidence_class"] == smoke.REAL_EVIDENCE and pkg["pointer"]["run_id"] == rid


def test_s2d01_two_real_runs_get_distinct_run_ids():
    assert smoke.generate_run_id() != smoke.generate_run_id()


def test_s2d01_unwritable_evidence_is_not_silent_success(cli_real, capsys):
    rc = smoke.main(_real_argv("--output-dir", str(cli_real.parent / "dis_dizin")))
    assert rc == 3  # çıktı dizini istekten ÖNCE reddedilir


def test_s2d01_save_failure_returns_nonzero(cli_real, monkeypatch, capsys):
    def boom(*a, **k):
        raise OSError("disk dolu")
    monkeypatch.setattr(smoke, "save_smoke_reports", boom)
    assert smoke.main(_real_argv("--output-dir", str(cli_real / "p6_s5_s2d"))) == 4


def test_s2d01_run_id_collision_rejected_before_any_request(cli_real, monkeypatch):
    out = cli_real / "p6_s5_s2d"
    (out / "runs" / "dup").mkdir(parents=True)
    rec = Recorder(GOOD)
    monkeypatch.setattr(r108, "http_post_solve_request", rec)
    assert smoke.main(_real_argv("--output-dir", str(out), "--run-id", "dup")) == 3
    assert rec.payloads == []


def test_s2d01_failed_real_run_saved_but_pointer_untouched(cli_real, monkeypatch):
    out = cli_real / "p6_s5_s2d"
    assert smoke.main(_real_argv("--output-dir", str(out), "--run-id", "good")) == 0
    ptr = (out / smoke.SMOKE_POINTER).read_bytes()
    monkeypatch.setattr(r108, "http_post_solve_request", Recorder({**GOOD, CPSAT: (500, {}, 1.0, False, "X")}))
    assert smoke.main(_real_argv("--output-dir", str(out), "--run-id", "bad")) == 1
    assert (out / "runs" / "bad" / smoke.PACKAGE_MANIFEST).exists()
    assert (out / smoke.SMOKE_POINTER).read_bytes() == ptr


# --- S2D-02: output-dir (kapsamlı test yukarıda) ----------------------------
def test_s2d02_cli_rejects_outside_dir_before_run(cli_real, tmp_path, monkeypatch):
    rec = Recorder(GOOD)
    monkeypatch.setattr(r108, "http_post_solve_request", rec)
    assert smoke.main(_real_argv("--output-dir", str(tmp_path / "smoke"))) == 3
    assert rec.payloads == [] and not (tmp_path / "smoke").exists()


# --- S2D-03: sayısal doğrulama ve provenans ---------------------------------
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_s2d03_nonfinite_cost_fails(bad):
    r, cls, _ = smoke.classify_response(CPSAT, 200, ok_body(CPSAT, cost=bad), False, None)
    assert r == "FAIL" and cls == "MISSING_OR_INVALID_COST"


@pytest.mark.parametrize("wall", [None, float("nan"), float("inf"), -0.1, True, "1"])
def test_s2d03_invalid_wall_fails(wall):
    for solver, st, pf in ((CPSAT, "OPTIMAL", "PROVEN_OPTIMAL"), (LNS, "FEASIBLE", "NONE")):
        r, cls, info = smoke.classify_response(solver, 200, ok_body(solver, st, pf, wall=wall), False, None)
        assert r == "FAIL" and cls == "MISSING_OR_INVALID_SOLVER_WALL"


def test_s2d03_zero_wall_and_finite_cost_pass():
    r, _, _ = smoke.classify_response(CPSAT, 200, ok_body(CPSAT, wall=0.0), False, None)
    assert r == "PASS"


@pytest.mark.parametrize("lat", [None, float("nan"), float("inf"), -1.0])
def test_s2d03_invalid_latency_fails_and_blocks_second(lat):
    rec = Recorder({**GOOD, CPSAT: (200, ok_body(CPSAT), lat, False, None)})
    res = smoke.run_two_run_smoke(mock=True, http_post_fn=rec, run_id="t1")
    assert res["status"] == "MOCK_FAIL" and res["records"][0]["result_class"] == "INVALID_LATENCY"
    assert res["records"][1]["error_code"] == smoke.BLOCKED_CODE and len(rec.payloads) == 1


def test_s2d03_injected_transport_is_not_real_evidence():
    """Enjekte taşıyıcıyla 'gerçek yol' çalışsa bile sonuç mock etiketlidir (trusted fixture YOK)."""
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"), http_post_fn=Recorder(GOOD))
    assert res["evidence_class"] == smoke.MOCK_EVIDENCE and res["status"] == "MOCK_PASS"
    assert res["network_provenance"] == "INJECTED_TRANSPORT_NOT_REAL_NETWORK"
    assert all(r["real_uvicorn_latency_ms"] == "NOT_RUN" for r in res["records"])


def test_s2d03_mock_cannot_be_promoted_to_real_pointer(root):
    res, _ = run_mock(GOOD)
    forged = {**res, "evidence_class": smoke.REAL_EVIDENCE, "status": "PASS",
              "network_provenance": "ACTUAL_SOCKET_DEFAULT_TRANSPORT"}
    forged["records"] = [{**r, "evidence_class": smoke.REAL_EVIDENCE} for r in res["records"]]
    with pytest.raises(smoke.SmokeGateError, match="yetkili"):
        smoke.save_smoke_reports(forged, root / "run_a", "f1")
    assert not (root / "run_a" / smoke.SMOKE_POINTER).exists()
    assert not (root / "run_a" / "runs" / "f1").exists()


def test_s2d03_tampered_real_result_rejected(root, trusted):
    res = _real_pass_result()
    res["records"][0]["cost"] = 1.0  # yürütmeden sonra değiştirildi -> özet uyuşmaz
    with pytest.raises(smoke.SmokeGateError):
        smoke.save_smoke_reports(res, root / "run_a", "r1")


def test_s2d03_default_transport_check_positive_contract():
    """S2F-01 / S2F-03: Patch yapılmamış varsayılan callable kimlikleriyle sözleşme doğrudan True olmalı."""
    assert smoke._transport_is_trusted(None, None) is True


def test_s2d03_default_transport_check_rejects_foreign_fakes():
    """Yabancı veya enjekte edilmiş taşıyıcılar False dönmeli."""
    assert smoke._transport_is_trusted(lambda: None, None) is False
    assert smoke._transport_is_trusted(None, lambda *a: None) is False
    assert smoke._transport_is_trusted(lambda: None, lambda *a: None) is False


def test_s2d03_monkeypatched_server_or_fake_wrapped_untrusted(monkeypatch):
    """S2F-01: Sahte __wrapped__ veya monkeypatched callable gerçek taşıyıcıya terfi edemez."""
    def fake_srv(*a, **k):
        pass
    monkeypatch.setattr(smoke, "start_isolated_smoke_uvicorn_server", fake_srv)
    assert smoke._transport_is_trusted(None, None) is False

    @contextlib.contextmanager
    def fake_cm(*a, **k):
        yield "http://127.0.0.1:8000"
    monkeypatch.setattr(smoke, "start_isolated_smoke_uvicorn_server", fake_cm)
    assert smoke._transport_is_trusted(None, None) is False

    # Sahte __wrapped__ ile aldatmaya çalışılsa bile kanonik kimlik denetimi fail-closed korur
    fake_cm.__wrapped__ = smoke._CANONICAL_SMOKE_UVICORN_SERVER.__wrapped__
    assert smoke._transport_is_trusted(None, None) is False


def test_s2f02_server_rejects_non_127_0_0_1_hosts():
    """S2F-02: start_isolated_smoke_uvicorn_server host!='127.0.0.1' verildiğinde fail-closed reddeder."""
    forbidden_hosts = ["0.0.0.0", "localhost", "192.168.1.1", "10.0.0.1", "example.com", "::1"]
    for h in forbidden_hosts:
        with pytest.raises(smoke.SmokeGateError, match="G2 fail-closed"):
            with smoke.start_isolated_smoke_uvicorn_server(host=h):
                pass


def test_s2d03_monkeypatched_r108_fakes_are_untrusted(monkeypatch):
    monkeypatch.setattr(smoke, "start_isolated_smoke_uvicorn_server", lambda **k: _Ctx("http://127.0.0.1:9"))
    monkeypatch.setattr(r108, "http_post_solve_request", Recorder(GOOD))
    assert smoke._transport_is_trusted(None, None) is False
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD)
    assert res["evidence_class"] == smoke.MOCK_EVIDENCE


# --- S2D-04: HEAD sabitleme --------------------------------------------------
def test_s2d04_head_mismatch_blocks_before_request():
    rec = Recorder(GOOD)
    with pytest.raises(smoke.SmokeGateError, match="HEAD"):
        smoke.run_two_run_smoke(
            mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
            git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: "b" * 40,
            server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"), http_post_fn=rec)
    assert rec.payloads == []


@pytest.mark.parametrize("bad", [None, "", "abc", "A" * 40, "a" * 39])
def test_s2d04_expected_head_required_and_wellformed(bad):
    with pytest.raises(smoke.SmokeGateError):
        smoke.run_two_run_smoke(
            mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
            git_status_runner=lambda: "", expected_head_sha=bad, git_head_runner=lambda: HEAD,
            server_ctx_factory=lambda: _Ctx("http://127.0.0.1:9"), http_post_fn=Recorder(GOOD))


def test_s2d04_head_sha_recorded_in_result_and_clean_tree_alone_insufficient(trusted):
    res = _real_pass_result()
    assert res["git_head_sha"] == HEAD
    with pytest.raises(smoke.SmokeGateError):
        smoke.check_clean_git_tree(lambda: "", None, lambda: HEAD)


def test_s2d04_cli_real_without_expected_head_blocked(monkeypatch, root):
    monkeypatch.setenv(smoke.SMOKE_ENV_VAR, smoke.SMOKE_ENV_VALUE)
    assert smoke.main(["--authorize-smoke", "--confirm-smoke-run", "--output-dir", str(root / "x")]) == 3


# --- S2F: HTTP /health çağrısı yapmadan TCP readiness ve tam 2 solve sınırı ---
def test_smoke_server_uses_tcp_probe_and_zero_health_http_calls(monkeypatch):
    """Smoke sunucusu HTTP /health çağırmaz; yalnızca TCP bağlanabilirlik denetimi yapar."""
    class FakeProc:
        def poll(self):
            return None
        def terminate(self):
            pass
        def wait(self, timeout=None):
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProc())

    http_calls = {"health": 0, "any": 0}

    def fake_urlopen(*a, **kw):
        http_calls["any"] += 1
        raise AssertionError("Readiness sırasında HTTP isteği gönderilemez!")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    tcp_probes = {"n": 0}

    def fake_tcp_probe(host, port, timeout):
        tcp_probes["n"] += 1
        return True

    with smoke.start_isolated_smoke_uvicorn_server(
        host="127.0.0.1", port=12345, startup_timeout_sec=1.0, tcp_probe_fn=fake_tcp_probe
    ) as base_url:
        assert base_url == "http://127.0.0.1:12345"

    assert tcp_probes["n"] >= 1
    assert http_calls["any"] == 0


def test_smoke_strictly_zero_http_requests_before_solve_and_max_two_post_solves(trusted, monkeypatch):
    """G8 kapısı: İlk solve öncesinde tam 0 HTTP isteği; toplamda tam olarak 2 POST /v1/solve."""
    http_log = []
    recorder = Recorder(GOOD)

    def tracking_post(url, payload, timeout):
        http_log.append({"url": url, "method": "POST", "solver": payload.get("solver")})
        return recorder(url, payload, timeout)

    class FakeProc:
        def poll(self):
            return None
        def terminate(self):
            pass
        def wait(self, timeout=None):
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProc())

    def no_http(*a, **kw):
        http_log.append({"method": "GET_OR_OTHER", "args": a})
        raise AssertionError("HTTP /health gönderilmemeli!")

    monkeypatch.setattr(urllib.request, "urlopen", no_http)

    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(
            host="127.0.0.1", port=9999, startup_timeout_sec=1.0, tcp_probe_fn=lambda *a: True
        ),
        http_post_fn=tracking_post,
    )
    assert res["status"] == "PASS"
    assert len(http_log) == 2
    assert [req["solver"] for req in http_log] == ["cp_sat", "adaptive_lns_matched"]
    assert all(req["method"] == "POST" for req in http_log)


def test_smoke_tcp_readiness_timeout_fails_closed(trusted, monkeypatch):
    """TCP portu açılmazsa Uvicorn hazır sayılmaz -> SERVER_STARTUP_FAILED -> ikinci koşu BLOCKED."""
    class FakeProc:
        def poll(self):
            return None
        def terminate(self):
            pass
        def wait(self, timeout=None):
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProc())
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(
            host="127.0.0.1", port=9999, startup_timeout_sec=0.1, tcp_probe_fn=lambda *a: False
        ),
        http_post_fn=rec,
    )
    assert rec.payloads == []
    assert res["status"] == "FAIL"
    assert res["records"][0]["result_class"] == "SERVER_STARTUP_FAILED"
    assert res["records"][1]["result_class"] == "BLOCKED_BY_PREVIOUS_FAILURE"
    # S2G: Başlangıç tanılaması kaydı denetimi
    diag = res["records"][0].get("startup_diagnostics")
    assert isinstance(diag, dict)
    assert diag["ready"] is False
    assert diag["timed_out"] is True
    assert diag["early_crash"] is False


def test_smoke_startup_diagnostics_captured_on_early_crash(trusted, monkeypatch):
    """S2G-01: Uvicorn alt-süreci erken çöktüğünde stderr ve exit_code tanılaması yakalanır."""
    class CrashingProc:
        def __init__(self, *args, **kwargs):
            self.stderr_file = kwargs.get("stderr")
            if self.stderr_file and hasattr(self.stderr_file, "write"):
                self.stderr_file.write(b"MemoryError: failed to allocate virtual memory\n")
                self.stderr_file.flush()

        def poll(self):
            return 137

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 137

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", CrashingProc)
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(
            host="127.0.0.1", port=9998, startup_timeout_sec=0.5, tcp_probe_fn=lambda *a: False
        ),
        http_post_fn=rec,
    )
    assert res["status"] == "FAIL"
    rec1 = res["records"][0]
    assert rec1["result_class"] == "SERVER_STARTUP_FAILED"
    diag = rec1.get("startup_diagnostics")
    assert isinstance(diag, dict)
    assert diag["exit_code"] == 137
    assert diag["ready"] is False
    assert diag["early_crash"] is True
    assert "MemoryError" in diag["stderr_tail"]


def test_diagnose_rlimit_feasibility_offline_mock(monkeypatch, capsys):
    """S2G-01 & S2G-04: check_rlimit_feasibility() ve onay bayraklı CLI ağsız mock ile doğrulanır."""
    class FakeProcSuccess:
        def __init__(self, *a, **kw):
            self.returncode = 0
        def communicate(self, timeout=None):
            return b"IMPORT_OK\n", b""

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProcSuccess())
    diag_ok = smoke.check_rlimit_feasibility(rlimit_bytes=1024 * 1024 * 1024)
    assert diag_ok["feasible"] is True
    assert diag_ok["diagnostic_summary"] == "FEASIBLE"
    assert diag_ok["rlimit_as_mib"] == 1024.0
    # S2G-04: İspat kapsamı ve 512 MiB tavanı denetimi
    assert diag_ok["proof_scope"] == "MODULE_IMPORT_FEASIBILITY_ONLY_NO_SOLVE_NO_LOAD"
    assert diag_ok["virtual_memory_ceiling_status"] == "512_MIB_UNCHANGED"
    assert "Yalnızca modül içe aktarma" in diag_ok["scope_limitation"]

    class FakeProcTimeout:
        def __init__(self, *a, **kw):
            self.returncode = None
        def communicate(self, timeout=None):
            if timeout:
                raise subprocess.TimeoutExpired(cmd="fake", timeout=timeout)
            return b"", b"ENOMEM\n"
        def kill(self):
            self.returncode = -9

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProcTimeout())
    diag_fail = smoke.check_rlimit_feasibility(rlimit_bytes=512 * 1024 * 1024)
    assert diag_fail["feasible"] is False
    assert diag_fail["timed_out"] is True
    assert diag_fail["diagnostic_summary"] == "TIMEOUT_ALLOCATOR_SPIN"

    # S2G-01: Onaysız CLI çağrısı fail-closed [BLOCKED] ve rc=2 ile reddedilir
    rc_blocked = smoke.main(["--diagnose-rlimit"])
    assert rc_blocked == 2
    err_out = capsys.readouterr().err
    assert "[BLOCKED]" in err_out
    assert "--confirm-subprocess-diagnostic" in err_out

    # S2G-01: Açık onay bayrağı verildiğinde başarıyla yürütülür
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: FakeProcSuccess())
    rc = smoke.main(["--diagnose-rlimit", "--confirm-subprocess-diagnostic"])
    assert rc == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "diagnostic_summary" in data
    assert data["proof_scope"] == "MODULE_IMPORT_FEASIBILITY_ONLY_NO_SOLVE_NO_LOAD"


def test_startup_diagnostics_stderr_tail_bounded_memory(trusted, monkeypatch):
    """S2G-02: stderr dosyasından yalnız son 2048 byte okunur; keyfi büyük çıktı RAM'e yüklenmez."""
    large_payload = b"A" * 100000 + b"CRITICAL_STARTUP_ERROR\n"

    class LargeOutputProc:
        def __init__(self, *args, **kwargs):
            self.stderr_file = kwargs.get("stderr")
            if self.stderr_file and hasattr(self.stderr_file, "write"):
                self.stderr_file.write(large_payload)
                self.stderr_file.flush()

        def poll(self):
            return 1

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 1

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", LargeOutputProc)
    rec = Recorder(GOOD)
    res = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(
            host="127.0.0.1", port=9998, startup_timeout_sec=0.5, tcp_probe_fn=lambda *a: False
        ),
        http_post_fn=rec,
    )
    rec1 = res["records"][0]
    diag = rec1["startup_diagnostics"]
    assert len(diag["stderr_tail"]) <= 2048
    assert "CRITICAL_STARTUP_ERROR" in diag["stderr_tail"]


def test_startup_diagnostics_no_leak_between_runs(trusted, monkeypatch):
    """S2G-03: Önceki çalıştırmanın tanılaması özel/enjekte factory kullanan yeni çalıştırmaya sızmaz."""
    # 1. Koşu: Çöken Uvicorn sunucusu ile tanılama üret
    class CrashingProc:
        def __init__(self, *args, **kwargs):
            self.stderr_file = kwargs.get("stderr")
            if self.stderr_file and hasattr(self.stderr_file, "write"):
                self.stderr_file.write(b"FIRST_RUN_SPECIFIC_ERROR\n")
                self.stderr_file.flush()
        def poll(self):
            return 143
        def terminate(self):
            pass
        def wait(self, timeout=None):
            return 143
        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", CrashingProc)
    rec = Recorder(GOOD)
    res1 = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=lambda: smoke.start_isolated_smoke_uvicorn_server(
            host="127.0.0.1", port=9998, startup_timeout_sec=0.5, tcp_probe_fn=lambda *a: False
        ),
        http_post_fn=rec,
        run_id="run-20261117-000001",
    )
    diag1 = res1["records"][0]["startup_diagnostics"]
    assert diag1["exit_code"] == 143
    assert "FIRST_RUN_SPECIFIC_ERROR" in diag1["stderr_tail"]
    assert diag1.get("run_id") == "run-20261117-000001"

    # 2. Koşu: Tanılama üretmeyen fake sunucu factory ile çalıştır
    @contextlib.contextmanager
    def fake_empty_server():
        yield None

    res2 = smoke.run_two_run_smoke(
        mock=False, authorize_smoke=True, confirm_smoke_run=True, env=APPROVAL_ENV,
        git_status_runner=lambda: "", expected_head_sha=HEAD, git_head_runner=lambda: HEAD,
        server_ctx_factory=fake_empty_server,
        http_post_fn=rec,
        run_id="run-20261117-000002",
    )
    diag2 = res2["records"][0]["startup_diagnostics"]
    # 1. koşunun verileri (143 ve FIRST_RUN_SPECIFIC_ERROR) 2. koşuya SIZMAMALI!
    assert diag2["exit_code"] is None
    assert diag2["stderr_tail"] == ""
    assert "FIRST_RUN_SPECIFIC_ERROR" not in diag2["stderr_tail"]
    assert diag2["run_id"] == "run-20261117-000002"
    assert diag2["diagnostics_source"] == "EXTERNAL_OR_INJECTED_FACTORY_NO_DIAGNOSTICS"


