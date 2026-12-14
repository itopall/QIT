"""#372 (K4) araçları için odak testleri.

Gerçek ağ, sunucu, çözücü veya cgroup kullanılmaz: HTTP yanıtları enjekte edilen sahte taşıma
ile üretilir, cgroup ve /proc ağaçları `tmp_path` altında sahte dizinlerdir.
Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (DRAFT — NOT SEALED).
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path
from typing import Any, Dict, List

import pytest

import scripts.analyze_k4 as ak
import scripts.k4_server_sampler as samp
import scripts.run_k4_load as rk

REPO = Path(__file__).resolve().parents[1]
K4_DOCS = REPO / "docs" / "reports" / "k4"
SECRET_USER = "pilot-user-secret-name"
SECRET_PASS = "S3cr3t-Pa55-xyz"
SECRET_COOKIE = "cookie-secret-value-123"
CREDS = {"u01": {"username": SECRET_USER, "password": SECRET_PASS},
         "u02": {"username": "second-user", "password": "another-pass-789"}}


# ---------------------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------------------

def write_plan(tmp_path: Path, *, tamper: bool = False) -> Path:
    payload = tmp_path / "solve.json"
    payload.write_text('{"problem": "x"}', encoding="utf-8")
    sha = hashlib.sha256(payload.read_bytes()).hexdigest()
    if tamper:
        payload.write_text('{"problem": "y"}', encoding="utf-8")
    plan = {
        "schema": rk.PLAN_SCHEMA,
        "scenario": "S1",
        "payloads": {"solve": {"path": "solve.json", "sha256": sha}},
        "users": [
            {"alias": "u01", "actions": [
                {"label": "page", "method": "GET", "path": "/"},
                {"label": "solve", "method": "POST", "path": "/v1/solve", "payload": "solve", "concurrency": 1},
            ]},
            {"alias": "u02", "actions": [{"label": "health", "method": "GET", "path": "/health"}]},
        ],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def creds_file(tmp_path: Path, mode: int = 0o600) -> Path:
    p = tmp_path / "creds.json"
    p.write_text(json.dumps(CREDS), encoding="utf-8")
    os.chmod(p, mode)
    return p


class FakeTransport:
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        if url.endswith("/"):
            return 200, [("Set-Cookie", f"qit_production_v2={SECRET_COOKIE}; HttpOnly; SameSite=Strict")], b"<html></html>"
        if url.endswith("/v1/solve"):
            return 200, [], json.dumps({"validation_status": "VALID"}).encode()
        return 200, [], b'{"status": "ok"}'


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("ağ bağlantısı açılmamalıydı")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ---------------------------------------------------------------------------------------
# run_k4_load: kapılar
# ---------------------------------------------------------------------------------------

def test_dry_run_is_default_and_opens_no_network(tmp_path, no_network, capsys):
    plan = write_plan(tmp_path)
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path))], environ={})
    out = capsys.readouterr().out
    assert rc == 0
    assert '"mode": "DRY_RUN"' in out and '"network": "NOT_OPENED"' in out
    assert SECRET_USER not in out and SECRET_PASS not in out


def test_real_run_refused_without_flags(tmp_path, capsys):
    plan = write_plan(tmp_path)
    transport = FakeTransport()
    env = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--base-url", "https://k4.test", "--out-dir", str(tmp_path / "run")], transport=transport, environ=env)
    assert rc == 2 and transport.calls == []
    assert "K4 kapısı reddetti" in capsys.readouterr().err
    assert not (tmp_path / "run").exists()


def test_real_run_refused_without_env(tmp_path):
    plan = write_plan(tmp_path)
    transport = FakeTransport()
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(tmp_path / "run"),
                  "--expected-plan-sha256", rk.load_plan(plan).sha256], transport=transport, environ={})
    assert rc == 2 and transport.calls == []


def test_real_run_refused_on_plan_sha_mismatch(tmp_path):
    plan = write_plan(tmp_path)
    transport = FakeTransport()
    env = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(tmp_path / "run"),
                  "--expected-plan-sha256", "0" * 64], transport=transport, environ=env)
    assert rc == 2 and transport.calls == []


def test_frozen_payload_sha_gate(tmp_path):
    plan = write_plan(tmp_path, tamper=True)
    with pytest.raises(rk.K4GateError, match="SHA-256"):
        rk.load_plan(plan)


def test_credentials_file_permissions_enforced(tmp_path):
    with pytest.raises(rk.K4GateError, match="0600"):
        rk.load_credentials(creds_file(tmp_path, 0o644), environ={})


def test_credentials_from_env_and_repr_redacted():
    creds = rk.load_credentials(None, environ={rk.CREDENTIALS_ENV_KEY: json.dumps(CREDS)})
    assert SECRET_PASS not in repr(creds) and SECRET_USER not in repr(creds)
    with pytest.raises(rk.K4GateError):
        rk.load_credentials(None, environ={})


def test_authorized_run_records_without_secrets(tmp_path, capsys):
    plan = write_plan(tmp_path)
    transport = FakeTransport()
    env = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}
    out_dir = tmp_path / "run"
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(out_dir),
                  "--expected-plan-sha256", rk.load_plan(plan).sha256, "--run-id", "k4-test"],
                 transport=transport, environ=env)
    assert rc == 0
    stdout = capsys.readouterr().out
    lines = (out_dir / "client" / "requests.jsonl").read_text(encoding="utf-8")
    meta = (out_dir / "client" / "run_meta.json").read_text(encoding="utf-8")
    for blob in (lines, meta, stdout):
        for secret in (SECRET_USER, SECRET_PASS, SECRET_COOKIE, "Basic "):
            assert secret not in blob
    recs = [json.loads(x) for x in lines.splitlines()]
    assert len(recs) == 3 and {r["user"] for r in recs} == {"u01", "u02"}
    solve = next(r for r in recs if r["label"] == "solve")
    assert solve["result_status"] == "VALID" and solve["payload_sha256"] and solve["cookie_names"] == ["qit_production_v2"]
    # Kullanıcı başına çerez kavanozu, tab kimliği, Origin ve Basic Auth gönderildi.
    u01 = [c for c in transport.calls if c["url"].endswith("/v1/solve")][0]["headers"]
    assert u01["Cookie"] == f"qit_production_v2={SECRET_COOKIE}"
    assert u01["Origin"] == "https://k4.test" and u01["Authorization"].startswith("Basic ")
    assert len(u01["x-qit-tab-id"]) == 36
    u02 = [c for c in transport.calls if c["url"].endswith("/health")][0]["headers"]
    assert "Cookie" not in u02  # u01'in çerezi u02'ye sızmaz


def test_out_dir_is_never_reused(tmp_path):
    plan = write_plan(tmp_path)
    (tmp_path / "run").mkdir()
    env = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}
    transport = FakeTransport()
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(tmp_path / "run"),
                  "--expected-plan-sha256", rk.load_plan(plan).sha256], transport=transport, environ=env)
    assert rc == 2 and transport.calls == []


def test_example_plan_validates():
    plan = rk.load_plan(K4_DOCS / "plan.example.json")
    assert plan.data["scenario"] == "S0"


# ---------------------------------------------------------------------------------------
# k4_server_sampler
# ---------------------------------------------------------------------------------------

def fake_server(tmp_path: Path, *, oom_kill: int = 0, worker_ppid: int = 100) -> Dict[str, Path]:
    cg = tmp_path / "cgroup"
    cg.mkdir()
    (cg / "memory.current").write_text("104857600\n")
    (cg / "memory.peak").write_text("209715200\n")
    (cg / "memory.max").write_text("1073741824\n")
    (cg / "memory.events").write_text(f"low 0\nhigh 0\nmax 0\noom 0\noom_kill {oom_kill}\noom_group_kill 0\n")
    (cg / "pids.current").write_text("12\n")
    (cg / "pids.peak").write_text("20\n")
    (cg / "pids.max").write_text("max\n")
    (cg / "cgroup.procs").write_text("100\n200\n")
    proc = tmp_path / "proc"
    for pid, ppid, cmd, rss, hwm in ((100, 1, b"python\0-m\0uvicorn", 40960, 51200),
                                     (200, worker_ppid, b"python\0-m\0qit_solver.http_worker", 81920, 102400)):
        d = proc / str(pid)
        d.mkdir(parents=True)
        (d / "cmdline").write_bytes(cmd)
        (d / "status").write_text(f"Name:\tpython\nPPid:\t{ppid}\nVmHWM:\t{hwm} kB\nVmRSS:\t{rss} kB\n")
    (proc / "self").mkdir()
    return {"cgroup": cg, "proc": proc}


def systemctl_runner(cmd):
    assert cmd[1] == "show" and "-p" in cmd
    return "MainPID=100\nNRestarts=0\nMemoryMax=1073741824\nTasksMax=4915\nInvocationID=abc\nActiveEnterTimestamp=x\n"


def test_sampler_reads_fake_cgroup_and_proc(tmp_path):
    fs = fake_server(tmp_path, oom_kill=1)
    s = samp.take_sample(cgroup_dir=fs["cgroup"], proc_root=fs["proc"], unit="qit-pilot.service",
                         runner=systemctl_runner, now=lambda: 1.0)
    assert s["memory_current"] == 104857600 and s["memory_peak"] == 209715200 and s["memory_max"] == 1073741824
    assert s["oom_kill"] == 1 and s["memory_events"]["oom"] == 0
    assert s["pids_peak"] == 20 and s["pids_max"] is None  # "max" sınırsız → oran hesaplanamaz
    assert s["cgroup_procs"] == [100, 200]
    assert s["main_pid"] == 100 and s["main_rss_kib"] == 40960 and s["nrestarts"] == 0
    assert s["worker_count"] == 1 and s["orphan_count"] == 0 and s["workers"][0]["vmhwm_kib"] == 102400


def test_sampler_marks_orphans_and_missing_files(tmp_path):
    fs = fake_server(tmp_path, worker_ppid=1)
    (fs["cgroup"] / "memory.peak").unlink()
    s = samp.take_sample(cgroup_dir=fs["cgroup"], proc_root=fs["proc"], unit="u", runner=systemctl_runner)
    assert s["memory_peak"] is None and s["orphan_count"] == 1
    s2 = samp.take_sample(cgroup_dir=fs["cgroup"], proc_root=fs["proc"], unit="u", runner=lambda _c: None)
    assert s2["main_pid"] is None and s2["worker_count"] is None and s2["nrestarts"] is None


def test_sampler_cli_snapshot_appends_jsonl(tmp_path):
    fs = fake_server(tmp_path)
    out = tmp_path / "server" / "cgroup.jsonl"
    argv = ["--cgroup-dir", str(fs["cgroup"]), "--proc-root", str(fs["proc"]), "--out", str(out),
            "--scenario", "S1", "--snapshot", "start"]
    assert samp.main(argv, runner=systemctl_runner) == 0
    assert samp.main(["--cgroup-dir", str(fs["cgroup"]), "--proc-root", str(fs["proc"]), "--out", str(out),
                      "--scenario", "S1", "--interval-s", "1", "--duration-s", "2"],
                     runner=systemctl_runner, sleep=lambda _s: None) == 0
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["kind"] for r in rows] == ["snapshot", "sample", "sample"] and rows[0]["point"] == "start"


def test_sampler_user_manager_flag_reads_user_units(tmp_path):
    """Yerel ön prova: `--user-manager` birimleri `systemctl --user show` ile okur; varsayılan sistem yöneticisidir."""
    fs = fake_server(tmp_path)
    seen: List[List[str]] = []

    def runner(cmd):
        seen.append(cmd)
        return systemctl_runner([cmd[0]] + [c for c in cmd[1:] if c != "--user"])

    out = tmp_path / "server" / "cgroup.jsonl"
    base = ["--cgroup-dir", str(fs["cgroup"]), "--proc-root", str(fs["proc"]), "--out", str(out), "--snapshot", "start"]
    assert samp.main(base, runner=runner) == 0
    assert samp.main(base + ["--user-manager"], runner=runner) == 0
    assert "--user" not in seen[0] and seen[1][1:3] == ["--user", "show"]
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["main_pid"] for r in rows] == [100, 100]


# ---------------------------------------------------------------------------------------
# analyze_k4
# ---------------------------------------------------------------------------------------

def thresholds(**over) -> Dict[str, Any]:
    th = json.loads((K4_DOCS / "thresholds.draft.json").read_text(encoding="utf-8"))
    th.update(over)
    return th


def rec(sc, label, status: Any = 200, seq=0, **kw):
    r = {"scenario": sc, "label": label, "http_status": status, "seq": seq, "latency_ms": 50.0,
         "t_start_mono": 0.0, "t_end_mono": 1.0, "user": "u01", "error_code": None, "result_status": None,
         "client_error": None}
    r.update(kw)
    return r


INSTANCES = ("a", "b")


def snaps(sc, oom=0, workers=0, orphans=0, instances=INSTANCES):
    """Senaryo başı/sonu anlık görüntüleri; `instances=(None,)` eski tek birim kaydıdır (`instance` alanı yok)."""
    out = []
    for inst in instances:
        extra = {} if inst is None else {"instance": inst}
        out += [{"scenario": sc, "kind": "snapshot", "point": "start", "oom_kill": oom, "worker_count": workers, **extra},
                {"scenario": sc, "kind": "snapshot", "point": "end", "orphan_count": orphans, "worker_count": 0, **extra}]
    return out


S0_RECS = [rec("S0", "unauth", 401, 1), rec("S0", "auth", 200, 2), rec("S0", "bad_origin", 400, 3)]
S0_EVENTS = [{"scenario": "S0", "kind": "nginx_t_ok", "value": True},
             {"scenario": "S0", "kind": "port_8000_external_closed", "value": True},
             {"scenario": "S0", "kind": "outside_wireguard_tcp_closed", "value": True}]


def s1_recs(m: int, busy_ok: bool = True, q: int = 5, same_user_status: int = 409) -> List[Dict[str, Any]]:
    """#408 merdiveni: 1, 2, m, m+q (hepsi 200; m üstü sırada), m+q+2 (m+q × 200, 2 × 503 kuyruk dolu)."""
    out = []
    seq = 10
    for k in sorted({1, 2, m, m + q, m + q + 2}):
        for i in range(k):
            seq += 1
            rid = f"rid-s1-{seq:06d}"
            qo = "immediate" if i < m else "queued" if i < m + q else "queue_full"
            if qo != "queue_full":
                out.append(rec("S1", "solve", 200, seq, concurrency=k, result_status="VALID", request_id=rid, qo=qo))
            else:
                out.append(rec("S1", "solve", 503 if busy_ok else 500, seq, concurrency=k, error_code="solver_busy",
                               request_id=rid, qo=qo))
    out += [rec("S1", "solve_same_user", 200, 90, concurrency=2, result_status="VALID"),
            rec("S1", "solve_same_user", same_user_status, 91, concurrency=2, error_code="solve_in_progress")]
    out += [rec("S1", "health", 200, 100 + i, latency_ms=20.0 + i) for i in range(20)]
    return out


def app_events_for(recs, m, *, instance_of=lambda r: "a", outcome_503="busy", max_active=None, queue_wait_ms=1000.0):
    """Çözüm kayıtlarından K3 `solve` olayları üretir: {örnek: {"events": [...], "skipped_lines": 0}}."""
    out = {i: {"events": [], "skipped_lines": 0} for i in INSTANCES}
    for r in recs:
        if r["label"] != "solve" or not r.get("request_id"):
            continue
        busy = r["http_status"] == 503
        qo = r.get("qo", "immediate")
        out[instance_of(r)]["events"].append(
            {"event": "solve", "request_id": r["request_id"], "status": r["http_status"],
             "outcome": outcome_503 if busy else "ok", "max_active": m if max_active is None else max_active,
             "queue_outcome": qo, "queue_wait_ms": queue_wait_ms if qo == "queued" else 0.0})
    return out


def test_analyze_s1_pass_when_all_measured_within_threshold():
    r1 = s1_recs(3)
    res = ak.analyze(S0_RECS + r1, snaps("S0") + snaps("S1"), S0_EVENTS, None, thresholds(max_active=3),
                     app_events_for(r1, 3))
    assert res["scenarios"]["S0"]["verdict"] == "PASS"
    assert res["scenarios"]["S1"]["verdict"] == "PASS", res["scenarios"]["S1"]["checks"]
    assert res["overall"] == "INCONCLUSIVE"  # S2–S11 koşulmadı → genel PASS olamaz


def test_analyze_missing_k1_threshold_is_inconclusive():
    res = ak.analyze(S0_RECS + s1_recs(3), snaps("S0") + snaps("S1"), S0_EVENTS, None, thresholds())
    assert res["scenarios"]["S1"]["verdict"] == "INCONCLUSIVE"


def test_analyze_missing_server_samples_is_inconclusive_never_pass():
    res = ak.analyze(S0_RECS + s1_recs(3), None, S0_EVENTS, None, thresholds(max_active=3))
    assert res["scenarios"]["S1"]["verdict"] == "INCONCLUSIVE"


def test_analyze_threshold_breach_fails():
    slow = s1_recs(3)
    for r in slow:
        if r["label"] == "health":
            r["latency_ms"] = 900.0
    res = ak.analyze(S0_RECS + slow, snaps("S0") + snaps("S1"), S0_EVENTS, None, thresholds(max_active=3),
                     app_events_for(slow, 3))
    assert res["scenarios"]["S1"]["verdict"] == "FAIL"
    assert res["overall"] == "REWORK"
    bad = s1_recs(3, busy_ok=False)
    res2 = ak.analyze(S0_RECS + bad, snaps("S0") + snaps("S1"), S0_EVENTS, None, thresholds(max_active=3),
                      app_events_for(bad, 3))
    assert res2["scenarios"]["S1"]["verdict"] == "FAIL"


def test_analyze_orphan_at_end_fails():
    r1 = s1_recs(3)
    res = ak.analyze(S0_RECS + r1, snaps("S0") + snaps("S1", orphans=1), S0_EVENTS, None, thresholds(max_active=3),
                     app_events_for(r1, 3))
    assert res["scenarios"]["S1"]["verdict"] == "FAIL"


def test_analyze_s0_failure_marks_rest_not_run():
    bad = [rec("S0", "unauth", 200, 1)] + S0_RECS[1:]
    res = ak.analyze(bad + s1_recs(3), snaps("S1"), S0_EVENTS, None, thresholds(max_active=3))
    assert res["scenarios"]["S0"]["verdict"] == "FAIL"
    assert all(res["scenarios"][f"S{i}"]["verdict"] == "NOT_RUN" for i in range(1, 11))
    assert res["scenarios"]["S11"]["verdict"] == "OUT_OF_SCOPE"  # pilotta LLM kapalı (#366)
    assert res["overall"] == "REWORK"


def test_analyze_s0_missing_operator_fact_inconclusive():
    res = ak.analyze(S0_RECS, None, S0_EVENTS[:1], None, thresholds())
    assert res["scenarios"]["S0"]["verdict"] == "INCONCLUSIVE"


def test_analyze_s0_requires_outside_wireguard_ports_closed():
    """#409: WireGuard dışından TCP 22/443/8000 kapalı olgusu yoksa INCONCLUSIVE, false ise FAIL."""
    without = [e for e in S0_EVENTS if e["kind"] != "outside_wireguard_tcp_closed"]
    res = ak.analyze(S0_RECS, None, without, None, thresholds())
    assert res["scenarios"]["S0"]["verdict"] == "INCONCLUSIVE"
    opened = without + [{"scenario": "S0", "kind": "outside_wireguard_tcp_closed", "value": False}]
    res = ak.analyze(S0_RECS, None, opened, None, thresholds())
    assert res["scenarios"]["S0"]["verdict"] == "FAIL"


def s2_inputs(peak_ratio=0.5, slope_kib_per_sample=0):
    th = thresholds(solve_time_limit_s=20, s2_queue_wait_p95_s=10)
    recs = [rec("S2", "solve", 200, i, latency_ms=5000.0, result_status="VALID", t_start_mono=i * 60.0,
                t_end_mono=i * 60.0 + 5, request_id=f"rid-s2-{i:06d}") for i in range(61)]
    recs += [rec("S2", "page", 200, 1000 + i, latency_ms=100.0) for i in range(20)]
    mmax = 1024 * 1024 * 1024
    samples = [{"scenario": "S2", "kind": "sample", "instance": inst, "t_epoch": i * 600.0,
                "memory_peak": int(mmax * peak_ratio), "memory_max": mmax, "oom_kill": 0,
                "main_rss_kib": 40000 + i * slope_kib_per_sample, "pids_peak": 20, "pids_max": 100, "nrestarts": 0}
               for inst in INSTANCES for i in range(7)]
    return recs, samples + snaps("S2"), th


def s2_app(recs, queue_wait_ms=2000.0):
    """S2 çözüm kayıtları için K3 `solve` olayları (#408 `queue_wait_ms` dahil)."""
    events = [{"event": "solve", "request_id": r["request_id"], "status": r["http_status"], "outcome": "ok",
               "max_active": 2, "queue_outcome": "queued", "queue_wait_ms": queue_wait_ms}
              for r in recs if r.get("request_id")]
    return {"a": {"events": events, "skipped_lines": 0}, "b": {"events": [], "skipped_lines": 0}}


def test_analyze_s2_queue_wait_and_user_limit_rules():
    """#408: kuyruk bekleme p95 eşiği (null → INCONCLUSIVE) ve ardışık döngüde 409'un FAIL sayılması."""
    recs, samples, th = s2_inputs()
    res = ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs, 20000.0))
    assert res["scenarios"]["S2"]["verdict"] == "FAIL"
    res = ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, dict(th, s2_queue_wait_p95_s=None),
                     s2_app(recs))
    assert res["scenarios"]["S2"]["verdict"] == "INCONCLUSIVE"
    recs[0].update(http_status=409, error_code="solve_in_progress", result_status=None)
    res = ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs))
    assert res["scenarios"]["S2"]["verdict"] == "FAIL"


def test_analyze_s2_pass_and_memory_breach():
    recs, samples, th = s2_inputs()
    res = ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs))
    assert res["scenarios"]["S2"]["verdict"] == "PASS", res["scenarios"]["S2"]["checks"]
    recs, samples, th = s2_inputs(peak_ratio=0.8)
    assert ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs))["scenarios"]["S2"]["verdict"] == "FAIL"
    # 10 dakikada ~10 MiB artış = ~60 MiB/saat > 50 MiB/saat
    recs, samples, th = s2_inputs(slope_kib_per_sample=10240)
    assert ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs))["scenarios"]["S2"]["verdict"] == "FAIL"


def test_analyze_s2_short_run_inconclusive():
    recs, samples, th = s2_inputs()
    recs = [r for r in recs if r["t_start_mono"] < 600]
    assert ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS, None, th, s2_app(recs))["scenarios"]["S2"]["verdict"] == "INCONCLUSIVE"


def test_analyze_s9_needs_child_vmhwm_per_problem_type():
    recs = [rec("S9", "solve", 200, 1, problem_type="production_scheduling", result_status="VALID"),
            rec("S9", "solve", 200, 2, problem_type="constrained_resource_allocation", result_status="VALID")]
    res = ak.analyze(S0_RECS + recs, snaps("S0") + snaps("S9"), S0_EVENTS, None, thresholds())
    assert res["scenarios"]["S9"]["verdict"] == "INCONCLUSIVE"  # VmHWM henüz raporlanmıyor (K1)
    for r in recs:
        r["child_vmhwm_kib"] = 300 * 1024
    assert ak.analyze(S0_RECS + recs, snaps("S0") + snaps("S9"), S0_EVENTS, None, thresholds())["scenarios"]["S9"]["verdict"] == "PASS"
    recs[0]["child_vmhwm_kib"] = 400 * 1024
    assert ak.analyze(S0_RECS + recs, snaps("S0") + snaps("S9"), S0_EVENTS, None, thresholds())["scenarios"]["S9"]["verdict"] == "FAIL"


def test_analyze_s3_nginx_429_source():
    recs = [rec("S3", "page", 200, i, user=f"u{i:02d}", source_address=f"10.80.0.{200 + i}", request_id=f"r{i}")
            for i in range(10)]
    seen = [{"status": 200, "upstream_status": "200", "request_id": f"r{i}", "remote_addr": f"10.80.0.{200 + i}"}
            for i in range(10)]
    nginx_ok = seen + [{"status": 429, "upstream_status": "429"}]  # uygulama kaynaklı (IMPORT_BUSY)
    nginx_bad = seen + [{"status": 429, "upstream_status": "-"}]   # nginx kaynaklı
    base = (S0_RECS + recs, snaps("S0") + snaps("S3"), S0_EVENTS)
    assert ak.analyze(*base, None, thresholds())["scenarios"]["S3"]["verdict"] == "INCONCLUSIVE"
    assert ak.analyze(*base, nginx_ok, thresholds())["scenarios"]["S3"]["verdict"] == "PASS"
    assert ak.analyze(*base, nginx_bad, thresholds())["scenarios"]["S3"]["verdict"] == "FAIL"


def test_analyze_manual_stop_fails():
    ev = S0_EVENTS + [{"scenario": "S1", "kind": "manual_stop", "value": True}]
    res = ak.analyze(S0_RECS + s1_recs(3), snaps("S0") + snaps("S1"), ev, None, thresholds(max_active=3))
    assert res["scenarios"]["S1"]["verdict"] == "FAIL"


def test_analyze_overall_pass_requires_every_scenario():
    """Tüm senaryolar PASS kurgulanabildiğinde genel hüküm PASS; biri eksilince değil."""
    th = thresholds(max_active=3, solver_timeout_s=30, solve_time_limit_s=20, s4_reject_statuses=[403],
                    s7b_required=False, s10_rto_s=60, s10_expected_lost_sessions_max=5, s11_llm_cap_reject_status=429,
                    s2_queue_wait_p95_s=10)
    recs2, samples2, _ = s2_inputs()
    v = dict(result_status="VALID")
    recs = S0_RECS + s1_recs(3) + recs2
    recs += [rec("S3", "page", 200, 300 + i, user=f"u{i:02d}", source_address=f"10.80.0.{200 + i}", request_id=f"r{i}")
             for i in range(10)]
    recs += [rec("S4", "cross_cookie", 403, 400), rec("S4", "cross_approval", 403, 401)]
    recs += [rec("S5", "import", 200, 500), rec("S5", "solve", 200, 501, **v)]
    recs += [rec("S6", "timeout_solve", 504, 600, latency_ms=31000.0), rec("S6", "after", 200, 601)]
    recs += [rec("S7", "rlimit", 507, 700), rec("S7", "solve", 200, 701, **v)]
    recs += [rec("S8", "abort", None, 800, client_error="ABORTED_BY_CLIENT"), rec("S8", "after", 200, 801)]
    recs += [rec("S9", "solve", 200, 900 + i, problem_type=p, child_vmhwm_kib=1000, **v)
             for i, p in enumerate(th["s9_problem_types"])]
    recs += [rec("S10", "recovery_solve", 200, 1000, t_start_epoch=105.0, result_status="VALID"),
             rec("S10", "other_instance", 200, 1001)]
    recs += [rec("S11", "health", 200, 1100, phase="llm_load"),
             rec("S11", "interpret", 200, 1104, phase="llm_load", llm_data_consent=False, data_sent_to_provider=False),
             rec("S11", "interpret", 502, 1101, phase="provider_outage", error_code="PROVIDER_FAILURE",
                 llm_data_consent=False),
             rec("S11", "solve", 200, 1102, phase="provider_outage", **v),
             rec("S11", "interpret", 429, 1103, phase="llm_cap", llm_data_consent=False)]
    samples = samples2 + [s for i in range(12) if i != 2 for s in snaps(f"S{i}")]
    samples += [{"scenario": "S5", "kind": "sample", "instance": inst, "worker_count": 5} for inst in INSTANCES]
    samples += s10_samples(restarted=True)
    events = S0_EVENTS + s10_events()
    nginx = [{"status": 200, "upstream_status": "200", "request_id": f"r{i}", "remote_addr": f"10.80.0.{200 + i}"}
             for i in range(10)]
    app = app_events_for([r for r in recs if r["scenario"] == "S1"], 3)
    app["a"]["events"] += s2_app(recs2)["a"]["events"]
    res = ak.analyze(recs, samples, events, nginx, th, app)
    expected = {f"S{i}": "PASS" for i in range(11)}
    expected["S11"] = "OUT_OF_SCOPE"  # pilotta LLM kapalı (#366); kapsam dışı senaryo genel hükmü bozmaz
    assert {k: v["verdict"] for k, v in res["scenarios"].items()} == expected, res["scenarios"]
    assert res["overall"] == "PASS"
    th_llm = dict(th, out_of_scope_scenarios={})
    res = ak.analyze(recs, samples, events, nginx, th_llm, app)
    assert res["scenarios"]["S11"]["verdict"] == "PASS" and res["overall"] == "PASS"
    res2 = ak.analyze([r for r in recs if r["scenario"] != "S10"], samples, events, nginx, th, app)
    assert res2["overall"] == "INCONCLUSIVE"


def s10_events(instance: Any = "a") -> List[Dict[str, Any]]:
    facts = [("fault_injected_epoch", 100.0), ("lost_sessions", 2), ("alarm_fired", True)]
    if instance is not None:
        facts.append(("fault_instance", instance))
    return [{"scenario": "S10", "kind": k, "value": v} for k, v in facts]


def s10_samples(restarted: bool) -> List[Dict[str, Any]]:
    """Öldürülen `a` örneğinin cgroup örnekleri; arızasızda `main_pid`/`nrestarts` değişmez (R2 ön provası)."""
    rows = [(90.0, 500, 0), (98.0, 500, 0)]
    rows += [(102.0, None, 0), (106.0, 777, 1)] if restarted else [(102.0, 500, 0), (106.0, 500, 0)]
    out = [{"scenario": "S10", "kind": "sample", "instance": "a", "t_epoch": t, "main_pid": pid, "nrestarts": nr}
           for t, pid, nr in rows]
    out += [{"scenario": "S10", "kind": "sample", "instance": "b", "t_epoch": t, "main_pid": 600, "nrestarts": 0}
            for t in (90.0, 106.0)]
    return out


def s10_result(samples, events, solve_start=105.0):
    th = thresholds(s10_rto_s=30, s10_expected_lost_sessions_max=5)
    recs = S0_RECS + [rec("S10", "recovery_solve", 200, 1000, t_start_epoch=solve_start, result_status="VALID"),
                      rec("S10", "other_instance", 200, 1001)]
    res = ak.analyze(recs, snaps("S0") + snaps("S10") + samples, S0_EVENTS + events, None, th)
    checks = {c["check"]: c for c in res["scenarios"]["S10"]["checks"]}
    return res["scenarios"]["S10"]["verdict"], checks


def test_s10_fault_effect_proven_by_restart_passes():
    v, c = s10_result(s10_samples(restarted=True), s10_events())
    assert c["fault_effect"]["verdict"] == "PASS" and c["fault_effect"]["detail"]["nrestarts"] == 1
    assert c["rto"]["verdict"] == "PASS" and v == "PASS"


def test_s10_ineffective_fault_makes_rto_inconclusive_not_pass():
    """R2 ön provası: arıza komutu etkisizken RTO ölçülse de hüküm verilmez (#372)."""
    v, c = s10_result(s10_samples(restarted=False), s10_events())
    assert c["fault_effect"]["verdict"] == "INCONCLUSIVE"
    assert c["rto"]["verdict"] == "INCONCLUSIVE" and c["rto"]["detail"]["measured"]["value"] == pytest.approx(5.05)
    assert v == "INCONCLUSIVE"
    # Etkisiz arızada kurtarma hiç olmasa bile FAIL değil INCONCLUSIVE.
    v, c = s10_result(s10_samples(restarted=False), s10_events(), solve_start=90.0)
    assert c["rto"]["verdict"] == "INCONCLUSIVE" and v == "INCONCLUSIVE"


def test_s10_fault_effect_requires_instance_fact_and_samples():
    v, c = s10_result(s10_samples(restarted=True), s10_events(instance=None))
    assert c["fault_effect"]["verdict"] == "INCONCLUSIVE" and "fault_instance" in c["fault_effect"]["detail"]
    assert c["rto"]["verdict"] == "INCONCLUSIVE" and v == "INCONCLUSIVE"
    # Yanlış örnek adlandırılırsa (b yeniden başlamadı) kanıt yok.
    _, c = s10_result(s10_samples(restarted=True), s10_events(instance="b"))
    assert c["fault_effect"]["verdict"] == "INCONCLUSIVE"
    # Arıza öncesi taban yoksa (yalnız arıza sonrası örnekler) kanıt sayılmaz.
    late = [s for s in s10_samples(restarted=True) if s["t_epoch"] > 100.0]
    _, c = s10_result(late, s10_events())
    assert c["fault_effect"]["verdict"] == "INCONCLUSIVE"
    # main_pid değişimi tek başına yeterli (nrestarts alanı yok).
    pid_only = [{k: v for k, v in s.items() if k != "nrestarts"} for s in s10_samples(restarted=True)]
    _, c = s10_result(pid_only, s10_events())
    assert c["fault_effect"]["verdict"] == "PASS" and c["fault_effect"]["detail"]["main_pid"] == 777


def test_analyze_cli_fail_closed_and_no_overwrite(tmp_path, capsys):
    run = tmp_path / "run"
    (run / "client").mkdir(parents=True)
    (run / "client" / "requests.jsonl").write_text("\n".join(json.dumps(r) for r in S0_RECS) + "\n", encoding="utf-8")
    th = tmp_path / "th.json"
    th.write_text(json.dumps(thresholds()), encoding="utf-8")
    assert ak.main(["--run-dir", str(run), "--thresholds", str(th)]) == 0
    summary = json.loads((run / "derived" / "summary.json").read_text())
    assert summary["overall"] == "INCONCLUSIVE"  # operatör olguları yok
    assert ak.main(["--run-dir", str(run), "--thresholds", str(th)]) == 2  # ezilmez
    (run / "client" / "requests.jsonl").write_text("{bozuk\n", encoding="utf-8")
    assert ak.main(["--run-dir", str(run), "--thresholds", str(th), "--out-dir", str(tmp_path / "d2")]) == 2


def test_analyze_rejects_wrong_threshold_schema():
    with pytest.raises(ValueError):
        ak.analyze([], None, None, None, {"schema": "x"})


# ---------------------------------------------------------------------------------------
# UAT şablonu ve protokol belgesi
# ---------------------------------------------------------------------------------------

def test_uat_template_and_schema_cover_twelve_steps():
    schema = json.loads((K4_DOCS / "uat_result.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["steps"]["minItems"] == 12
    assert "OPERATOR_REPORTED" not in schema["properties"]["steps"]["items"]["properties"]["result"]["enum"]
    md = (K4_DOCS / "UAT_RESULT_TEMPLATE.md").read_text(encoding="utf-8")
    assert all(f"N-UAT-{i:02d}" in md for i in range(1, 13))


def test_protocol_is_draft_not_sealed():
    text = (REPO / "docs" / "reports" / "K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md").read_text(encoding="utf-8")
    assert "DRAFT — NOT SEALED" in text
    for sc in ak.SCENARIOS:
        assert f"| {sc} |" in text


def test_load_client_default_timeout_exceeds_nginx_read_timeout():
    """#412: istemci varsayılan zaman aşımı nginx proxy_read_timeout'tan büyüktür (504'ü nginx üretir)."""
    import re

    from qit_solver.http_execution import MAX_TIMEOUT_LIMIT_SECONDS, QUEUE_WAIT_LIMIT_SECONDS

    text = (REPO / "deploy/pilot/nginx-qit-pilot.conf").read_text(encoding="utf-8")
    read = int(re.search(r"^\s*proxy_read_timeout\s+(\d+)s;", text, re.M).group(1))
    assert rk.DEFAULT_TIMEOUT_S > read > QUEUE_WAIT_LIMIT_SECONDS + MAX_TIMEOUT_LIMIT_SECONDS
    assert rk.build_parser().parse_args(["--plan", "p"]).timeout_s == rk.DEFAULT_TIMEOUT_S


def test_summarize_body_reads_nested_decision_result_status():
    """`/v1/decision/solve` sonucu `result` altında döner (yerel ön prova bulgusu); üst düzey durum önceliklidir."""
    nested = json.dumps({"analysis": {}, "problem": {}, "result": {"validation_status": "VALID"}}).encode()
    assert rk._summarize_body(nested)["result_status"] == "VALID"
    top = json.dumps({"validation_status": "INVALID", "result": {"validation_status": "VALID"}}).encode()
    assert rk._summarize_body(top)["result_status"] == "INVALID"
    assert rk._summarize_body(json.dumps({"result": "x"}).encode())["result_status"] is None


def test_summarize_body_reads_decision_compare_winner_status():
    """`/v1/decision/compare` üst düzeyde durum taşımaz; kazanan çözücünün `rows[].status` değeri okunur."""
    body = {"problem": {}, "best_valid_objective": 5, "winner_solver": "b", "quantum_included": False,
            "rows": [{"solver": "a", "status": "SKIPPED: x"}, {"solver": "b", "status": "VALID"}]}
    assert rk._summarize_body(json.dumps(body).encode())["result_status"] == "VALID"
    body["winner_solver"] = "missing"
    assert rk._summarize_body(json.dumps(body).encode())["result_status"] is None


def test_summarize_body_reads_decision_scenario_status():
    """`/v1/decision/scenario`: baseline durumu; senaryo varsa ve `VALID` değilse onun durumu."""
    base = {"problem": {}, "result": {"validation_status": "VALID"}, "analysis": {}}
    infeasible = {"baseline": base, "operation": {}, "scenario": None, "impact": {"feasible": False}}
    assert rk._summarize_body(json.dumps(infeasible).encode())["result_status"] == "VALID"
    bad = {"baseline": base, "scenario": {"result": {"validation_status": "INVALID"}}, "impact": {}}
    assert rk._summarize_body(json.dumps(bad).encode())["result_status"] == "INVALID"
    unknown = {"baseline": base, "scenario": {"result": {}}, "impact": {}}
    assert rk._summarize_body(json.dumps(unknown).encode())["result_status"] is None


def test_summarize_body_matches_real_decision_compare_and_scenario_shapes():
    """Gerçek `compare_solvers` ve `scenario` çıktısı (worker'ın döndürdüğü gövde) `VALID` okunur."""
    from qit_solver.decision import compare_solvers, scenario
    from qit_solver.model import parse_problem_dict
    raw = json.loads((REPO / "examples" / "parallel_machine_scheduling_sample.json").read_text(encoding="utf-8"))
    problem = parse_problem_dict(raw)
    cmp_body = json.dumps(compare_solvers(problem)).encode()
    assert rk._summarize_body(cmp_body)["result_status"] == "VALID"
    sc = scenario(problem, {"type": "due_date", "job": "A", "due_date": 1})
    assert rk._summarize_body(json.dumps(sc).encode())["result_status"] == "VALID"
