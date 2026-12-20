"""#372 (K4): protokol ve araçların K1 (#396), K2 (#395), K3 (#398) değişikliklerine hizası.

Yalnız enjekte HTTP taşıması, sahte cgroup/proc ağacı ve sahte saat kullanılır; gerçek ağ, sunucu,
nginx ve çözücü yoktur. Mevcut kapsam: tests/test_k4_tooling.py.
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
import scripts.k4_rollback_probe as rp
import scripts.k4_server_sampler as samp
import scripts.run_k4_load as rk

REPO = Path(__file__).resolve().parents[1]
K4_DOCS = REPO / "docs" / "reports" / "k4"
PROTOCOL = REPO / "docs" / "reports" / "K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md"
SECRET_PASS = "S3cr3t-Pa55-xyz"
CREDS = {"u01": {"username": "pilot-user-secret-name", "password": SECRET_PASS}}
ENV_LOAD = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}
ENV_PROBE = {rp.REAL_RUN_ENV_KEY: rp.REAL_RUN_ENV_VALUE}


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("ağ bağlantısı açılmamalıydı")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def creds_file(tmp_path: Path) -> Path:
    p = tmp_path / "creds.json"
    p.write_text(json.dumps(CREDS), encoding="utf-8")
    os.chmod(p, 0o600)
    return p


# ---------------------------------------------------------------------------------------
# run_k4_load: X-Request-ID ve LLM veri onayı
# ---------------------------------------------------------------------------------------

INTERPRET_PAYLOAD = {"text": "3 iş 2 makine", "interpreter": "llm", "provider": "anthropic"}


def write_interpret_plan(tmp_path: Path, actions: List[Dict[str, Any]], payload: Dict[str, Any] = INTERPRET_PAYLOAD) -> Path:
    body = tmp_path / "interpret.json"
    body.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    sha = hashlib.sha256(body.read_bytes()).hexdigest()
    plan = {"schema": rk.PLAN_SCHEMA, "scenario": "S11",
            "payloads": {"interpret": {"path": "interpret.json", "sha256": sha}},
            "users": [{"alias": "u01", "actions": actions}]}
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


class ScriptedTransport:
    """İstek başına sıradaki (durum, başlıklar, gövde) üçlüsünü döner; gönderilen istekleri saklar."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        status, headers_out, payload = self.responses.pop(0)
        return status, headers_out, json.dumps(payload).encode() if not isinstance(payload, bytes) else payload


def run_plan(tmp_path: Path, plan: Path, transport) -> List[Dict[str, Any]]:
    out = tmp_path / "run"
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path)), "--authorize-run",
                  "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(out),
                  "--expected-plan-sha256", rk.load_plan(plan).sha256, "--run-id", "k4-align"],
                 transport=transport, environ=ENV_LOAD)
    assert rc == 0
    return [json.loads(x) for x in (out / "client" / "requests.jsonl").read_text(encoding="utf-8").splitlines()]


def test_response_request_id_is_recorded_and_validated():
    ok = [("X-Request-ID", "0123456789abcdef0123456789abcdef")]
    assert rk.response_request_id(ok) == "0123456789abcdef0123456789abcdef"
    assert rk.response_request_id([("x-request-id", "kisa")]) is None            # 8 karakterden kısa
    assert rk.response_request_id([("X-Request-ID", "bad id with spaces!")]) is None
    assert rk.response_request_id([]) is None                                    # nginx'in kendi 429/504'ü
    assert rk.response_request_id(ok + ok) is None                               # çoklu başlık güvenilmez


def test_request_id_lands_in_client_record_without_secrets(tmp_path):
    plan = write_interpret_plan(tmp_path, [
        {"label": "health", "method": "GET", "path": "/health"},
        {"label": "page", "method": "GET", "path": "/"},
    ])
    rid = "aaaaaaaabbbbbbbbccccccccdddddddd"
    transport = ScriptedTransport([(200, [("X-Request-ID", rid)], {"status": "ok"}), (429, [], b"")])
    recs = run_plan(tmp_path, plan, transport)
    assert [r["request_id"] for r in recs] == [rid, None]
    assert SECRET_PASS not in json.dumps(recs)


def test_llm_consent_is_merged_into_body_and_recorded(tmp_path):
    plan = write_interpret_plan(tmp_path, [
        {"label": "interpret", "method": "POST", "path": "/v1/interpret", "payload": "interpret",
         "phase": "llm_load", "llm_data_consent": False},
        {"label": "interpret", "method": "POST", "path": "/v1/interpret", "payload": "interpret",
         "phase": "llm_consent", "llm_data_consent": True},
    ])
    transport = ScriptedTransport([(200, [], {"draft": {}, "data_sent_to_provider": False}),
                                   (200, [], {"draft": {}, "data_sent_to_provider": True})])
    recs = run_plan(tmp_path, plan, transport)
    sent = [json.loads(c["body"]) for c in transport.calls]
    assert sent[0]["llm_data_consent"] is False and sent[1]["llm_data_consent"] is True
    assert sent[0]["text"] == INTERPRET_PAYLOAD["text"]                           # yük korunur
    assert [r["llm_data_consent"] for r in recs] == [False, True]
    assert [r["data_sent_to_provider"] for r in recs] == [False, True]
    # Dondurulmuş yük dosyasının SHA-256'sı değişmez: kayıttaki değer dosyanınkidir.
    frozen = hashlib.sha256((tmp_path / "interpret.json").read_bytes()).hexdigest()
    assert {r["payload_sha256"] for r in recs} == {frozen}


def test_undeclared_consent_is_recorded_as_none_and_payload_declaration_is_read(tmp_path):
    act = {"method": "POST", "path": "/v1/interpret"}
    assert rk.effective_body_and_consent(act, b'{"interpreter": "llm"}') == (b'{"interpreter": "llm"}', None)
    body, consent = rk.effective_body_and_consent(act, b'{"interpreter": "llm", "llm_data_consent": true}')
    assert consent is True and body is not None
    assert rk.effective_body_and_consent({"path": "/v1/solve"}, b'{"llm_data_consent": true}')[1] is None


@pytest.mark.parametrize("action, why", [
    ({"method": "POST", "path": "/v1/solve", "payload": "interpret", "llm_data_consent": True}, "yalnız POST /v1/interpret"),
    ({"method": "POST", "path": "/v1/interpret", "payload": "interpret", "llm_data_consent": "evet"}, "bool"),
    ({"method": "GET", "path": "/v1/interpret", "llm_data_consent": True}, "yalnız POST /v1/interpret"),
])
def test_consent_flag_validation_rejects_misuse(tmp_path, action, why):
    plan = write_interpret_plan(tmp_path, [{"label": "interpret", **action}])
    with pytest.raises(rk.K4GateError, match=why):
        rk.load_plan(plan)


def test_consent_rejected_for_non_llm_payload_or_double_declaration(tmp_path):
    act = [{"label": "interpret", "method": "POST", "path": "/v1/interpret", "payload": "interpret",
            "llm_data_consent": True}]
    with pytest.raises(rk.K4GateError, match="interpreter=llm"):
        rk.load_plan(write_interpret_plan(tmp_path, act, {"text": "x", "interpreter": "deterministic"}))
    with pytest.raises(rk.K4GateError, match="hem yükte hem eylemde"):
        rk.load_plan(write_interpret_plan(tmp_path, act, {**INTERPRET_PAYLOAD, "llm_data_consent": False}))


def test_llm_plan_dry_run_opens_no_network(tmp_path, no_network, capsys):
    plan = write_interpret_plan(tmp_path, [{"label": "interpret", "method": "POST", "path": "/v1/interpret",
                                            "payload": "interpret", "llm_data_consent": False}])
    assert rk.main(["--plan", str(plan), "--credentials-file", str(creds_file(tmp_path))], environ={}) == 0
    assert '"network": "NOT_OPENED"' in capsys.readouterr().out


# ---------------------------------------------------------------------------------------
# k4_server_sampler: iki örnek
# ---------------------------------------------------------------------------------------

def fake_two_instances(tmp_path: Path, *, b_oom: int = 0, b_worker_ppid: int = 300) -> Dict[str, Path]:
    """cgroup kökü ve /proc: a (ana 100, çocuk 200) ve b (ana 300, çocuk 400). Çocuklar kendi cgroup'larında."""
    root = tmp_path / "cgroot"
    proc = tmp_path / "proc"
    layout = {"a": (100, 200, 0, 100), "b": (300, 400, b_oom, b_worker_ppid)}
    for inst, (main, child, oom, child_ppid) in layout.items():
        cg = root / samp.INSTANCE_CGROUP_TEMPLATE.format(instance=inst)
        cg.mkdir(parents=True)
        (cg / "memory.current").write_text("1000\n")
        (cg / "memory.peak").write_text(f"{2000 if inst == 'a' else 3000}\n")
        (cg / "memory.max").write_text("2684354560\n")
        (cg / "memory.events").write_text(f"oom_kill {oom}\n")
        (cg / "pids.current").write_text("5\n")
        (cg / "pids.peak").write_text("9\n")
        (cg / "pids.max").write_text("96\n")
        (cg / "cgroup.procs").write_text(f"{main}\n{child}\n")
        for pid, ppid, cmd in ((main, 1, b"python\0-m\0uvicorn"), (child, child_ppid, b"python\0-m\0qit_solver.http_worker")):
            d = proc / str(pid)
            d.mkdir(parents=True)
            (d / "cmdline").write_bytes(cmd)
            (d / "status").write_text(f"PPid:\t{ppid}\nVmHWM:\t5000 kB\nVmRSS:\t4000 kB\n")
    return {"root": root, "proc": proc}


def per_unit_runner(cmd):
    unit = cmd[2]
    main = {"qit-pilot@a.service": 100, "qit-pilot@b.service": 300}.get(unit)
    return None if main is None else f"MainPID={main}\nNRestarts=0\nMemoryMax=2684354560\nTasksMax=96\nInvocationID=x-{main}\n"


def test_default_targets_are_both_template_instances():
    args = samp.build_parser().parse_args(["--out", "x"])
    targets = samp.resolve_targets(args)
    assert [t["instance"] for t in targets] == ["a", "b"]
    assert targets[0]["unit"] == "qit-pilot@a.service"
    # systemd kaçışı: tire `\x2d` olarak, değişmez ters eğik çizgiyle (PR #396 notu).
    assert str(targets[1]["cgroup_dir"]) == "/sys/fs/cgroup/system.slice/system-qit\\x2dpilot.slice/qit-pilot@b.service"


def test_legacy_single_unit_mode_and_mixing_refused():
    parser = samp.build_parser()
    legacy = samp.resolve_targets(parser.parse_args(["--out", "x", "--unit", "qit-pilot.service"]))
    assert legacy == [{"instance": None, "unit": "qit-pilot.service", "cgroup_dir": Path(samp.DEFAULT_CGROUP_DIR)}]
    with pytest.raises(ValueError, match="birlikte"):
        samp.resolve_targets(parser.parse_args(["--out", "x", "--instance", "a", "--unit", "u"]))
    with pytest.raises(ValueError, match="geçersiz"):
        samp.resolve_targets(parser.parse_args(["--out", "x", "--instance", "../a"]))
    with pytest.raises(ValueError, match="tekrarlanamaz"):
        samp.resolve_targets(parser.parse_args(["--out", "x", "--instance", "a", "--instance", "a"]))


def test_sampler_cli_reads_each_instance_separately(tmp_path):
    fs = fake_two_instances(tmp_path, b_oom=1)
    out = tmp_path / "server" / "cgroup.jsonl"
    argv = ["--cgroup-root", str(fs["root"]), "--proc-root", str(fs["proc"]), "--out", str(out), "--scenario", "S7",
            "--phase", "s7b"]
    assert samp.main(argv + ["--snapshot", "start"], runner=per_unit_runner) == 0
    assert samp.main(argv + ["--interval-s", "1", "--duration-s", "2"], runner=per_unit_runner, sleep=lambda _s: None) == 0
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    snap = {r["instance"]: r for r in rows if r["kind"] == "snapshot"}
    assert snap["a"]["main_pid"] == 100 and snap["b"]["main_pid"] == 300
    assert snap["a"]["memory_peak"] == 2000 and snap["b"]["memory_peak"] == 3000
    assert snap["a"]["oom_kill"] == 0 and snap["b"]["oom_kill"] == 1
    assert snap["a"]["unit"] == "qit-pilot@a.service"
    # Öbür örneğin çocuğu yetim sayılmaz: her örnek yalnız kendi cgroup'undaki çocuğu görür.
    assert snap["a"]["worker_count"] == 1 and snap["a"]["orphan_count"] == 0
    assert snap["b"]["worker_count"] == 1 and snap["b"]["orphan_count"] == 0
    assert sorted(r["instance"] for r in rows if r["kind"] == "sample") == ["a", "a", "b", "b"]


def test_sampler_orphan_in_own_cgroup_is_counted_and_unreadable_procs_is_missing(tmp_path):
    fs = fake_two_instances(tmp_path, b_worker_ppid=1)  # b'nin çocuğu ana süreçten kopmuş
    common = dict(proc_root=fs["proc"], runner=per_unit_runner)
    cg_b = fs["root"] / samp.INSTANCE_CGROUP_TEMPLATE.format(instance="b")
    b = samp.take_sample(cgroup_dir=cg_b, unit="qit-pilot@b.service", instance="b", **common)
    assert b["orphan_count"] == 1
    (cg_b / "cgroup.procs").unlink()
    b2 = samp.take_sample(cgroup_dir=cg_b, unit="qit-pilot@b.service", instance="b", **common)
    assert b2["worker_count"] is None and b2["orphan_count"] is None  # çocuk kümesi bilinemez → eksik ölçüm


# ---------------------------------------------------------------------------------------
# analyze_k4: iki örnek, request_id eşleşmesi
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


def snap(sc, inst, point, **kw):
    base = {"scenario": sc, "kind": "snapshot", "point": point, "instance": inst}
    base.update({"oom_kill": 0, "worker_count": 0} if point == "start" else {"orphan_count": 0, "worker_count": 0})
    base.update(kw)
    return base


def snaps(sc, **per_instance):
    out = []
    for inst in ("a", "b"):
        out += [snap(sc, inst, "start", **per_instance.get(f"{inst}_start", {})),
                snap(sc, inst, "end", **per_instance.get(f"{inst}_end", {}))]
    return out


S0_RECS = [rec("S0", "unauth", 401, 1), rec("S0", "auth", 200, 2), rec("S0", "bad_origin", 400, 3)]
S0_EVENTS = [{"scenario": "S0", "kind": "nginx_t_ok", "value": True},
             {"scenario": "S0", "kind": "port_8000_external_closed", "value": True},
             {"scenario": "S0", "kind": "outside_wireguard_tcp_closed", "value": True}]


def verdict(res, sc):
    return res["scenarios"][sc]["verdict"]


def check_of(res, sc, name):
    return next(c for c in res["scenarios"][sc]["checks"] if c["check"] == name)


def run_scenario(sc, recs, samples, th, events=None, nginx=None, app=None):
    return ak.analyze(S0_RECS + recs, snaps("S0") + samples, S0_EVENTS + (events or []), nginx, th, app)


def test_common_checks_are_per_instance_and_fail_closed():
    th = thresholds()
    recs = [rec("S8", "abort", None, 1, client_error="ABORTED_BY_CLIENT"), rec("S8", "after", 200, 2)]
    ok = run_scenario("S8", recs, snaps("S8"), th)
    assert verdict(ok, "S8") == "PASS"
    names = {c["check"] for c in ok["scenarios"]["S8"]["checks"]}
    assert {"start_idle:a", "start_idle:b", "end_orphans:a", "end_orphans:b"} <= names
    # b örneğinin başlangıç görüntüsü eksik → yalnız o denetim INCONCLUSIVE, senaryo INCONCLUSIVE.
    partial = [s for s in snaps("S8") if not (s["instance"] == "b" and s["point"] == "start")]
    res = run_scenario("S8", recs, partial, th)
    assert check_of(res, "S8", "start_idle:b")["verdict"] == "INCONCLUSIVE" and verdict(res, "S8") == "INCONCLUSIVE"
    # b'de yetim → FAIL; a'daki PASS bunu gizlemez.
    res2 = run_scenario("S8", recs, snaps("S8", b_end={"orphan_count": 1}), th)
    assert check_of(res2, "S8", "end_orphans:a")["verdict"] == "PASS"
    assert check_of(res2, "S8", "end_orphans:b")["verdict"] == "FAIL" and verdict(res2, "S8") == "FAIL"


def test_legacy_instance_less_records_are_missing_when_instances_expected_but_ok_without():
    legacy = [{"scenario": "S8", "kind": "snapshot", "point": "start", "oom_kill": 0, "worker_count": 0},
              {"scenario": "S8", "kind": "snapshot", "point": "end", "orphan_count": 0, "worker_count": 0}]
    recs = [rec("S8", "abort", None, 1, client_error="ABORTED_BY_CLIENT"), rec("S8", "after", 200, 2)]
    strict = ak.analyze(S0_RECS + recs, snaps("S0") + legacy, S0_EVENTS, None, thresholds())
    assert verdict(strict, "S8") == "INCONCLUSIVE"
    loose = ak.analyze(S0_RECS + recs, snaps("S0") + legacy, S0_EVENTS, None, thresholds(instances=None))
    assert verdict(loose, "S8") == "PASS"


def s2_samples(a_peak=0.5, b_peak=0.5, b_nrestarts=0, drop_b=False):
    mmax = 2560 * 1024 * 1024
    out = []
    for inst, peak, nr in (("a", a_peak, 0), ("b", b_peak, b_nrestarts)):
        if inst == "b" and drop_b:
            continue
        out += [{"scenario": "S2", "kind": "sample", "instance": inst, "t_epoch": i * 600.0,
                 "memory_peak": int(mmax * peak), "memory_max": mmax, "oom_kill": 0, "main_rss_kib": 40000,
                 "pids_peak": 20, "pids_max": 96, "nrestarts": nr if i < 4 else nr} for i in range(7)]
    return out


def s2_recs():
    recs = [rec("S2", "solve", 200, i, latency_ms=5000.0, result_status="VALID", t_start_mono=i * 60.0,
                t_end_mono=i * 60.0 + 5, request_id=f"rid-s2-{i:06d}") for i in range(61)]
    return recs + [rec("S2", "page", 200, 1000 + i, latency_ms=100.0) for i in range(20)]


def s2_app():
    """S2 çözümlerinin K3 `solve` olayları; #408 kuyruk bekleme p95'i bunlardan hesaplanır."""
    events = [{"event": "solve", "request_id": r["request_id"], "status": 200, "outcome": "ok", "max_active": 2,
               "queue_outcome": "immediate", "queue_wait_ms": 0.0} for r in s2_recs() if r.get("request_id")]
    return {"a": {"events": events, "skipped_lines": 0}, "b": {"events": [], "skipped_lines": 0}}


def test_s2_judges_each_instance_and_reports_the_worse_one():
    th = thresholds(solve_time_limit_s=20, s2_queue_wait_p95_s=10)
    good = run_scenario("S2", s2_recs(), snaps("S2") + s2_samples(), th, app=s2_app())
    assert verdict(good, "S2") == "PASS", good["scenarios"]["S2"]["checks"]
    bad = run_scenario("S2", s2_recs(), snaps("S2") + s2_samples(b_peak=0.9), th)
    assert check_of(bad, "S2", "memory_peak_ratio:a")["verdict"] == "PASS"
    assert check_of(bad, "S2", "memory_peak_ratio:b")["verdict"] == "FAIL" and verdict(bad, "S2") == "FAIL"


def test_s2_missing_instance_samples_is_inconclusive_never_pass():
    res = run_scenario("S2", s2_recs(), snaps("S2") + s2_samples(drop_b=True), thresholds(solve_time_limit_s=20))
    assert check_of(res, "S2", "server_samples:b")["verdict"] == "INCONCLUSIVE"
    assert verdict(res, "S2") == "INCONCLUSIVE"


def test_s5_child_ceiling_is_per_instance():
    th = thresholds()
    recs = [rec("S5", "import", 200, 1), rec("S5", "solve", 200, 2, result_status="VALID")]

    def worker_samples(a, b):
        return [{"scenario": "S5", "kind": "sample", "instance": "a", "worker_count": a},
                {"scenario": "S5", "kind": "sample", "instance": "b", "worker_count": b}]

    assert verdict(run_scenario("S5", recs, snaps("S5") + worker_samples(4, 1), th), "S5") == "PASS"
    res = run_scenario("S5", recs, snaps("S5") + worker_samples(2, 5), th)  # b: 5 > MAX_ACTIVE+2
    assert check_of(res, "S5", "child_ceiling:b")["verdict"] == "FAIL"


def test_s7b_needs_oom_in_one_instance_and_stability_in_all():
    th = thresholds()
    recs = [rec("S7", "rlimit", 507, 1), rec("S7", "solve", 200, 2, result_status="VALID"),
            rec("S7", "survivor", 200, 3, phase="s7b")]

    def s7b(a_oom=(0, 0), b_oom=(0, 1), a_pid=(100, 100), b_pid=(300, 300), b_nr=(0, 0)):
        rows = []
        for i in range(2):
            rows.append({"scenario": "S7", "phase": "s7b", "kind": "sample", "instance": "a", "oom_kill": a_oom[i],
                         "main_pid": a_pid[i], "nrestarts": 0})
            rows.append({"scenario": "S7", "phase": "s7b", "kind": "sample", "instance": "b", "oom_kill": b_oom[i],
                         "main_pid": b_pid[i], "nrestarts": b_nr[i]})
        return rows

    assert verdict(run_scenario("S7", recs, snaps("S7") + s7b(), th), "S7") == "PASS"
    assert verdict(run_scenario("S7", recs, snaps("S7") + s7b(b_oom=(0, 0)), th), "S7") == "FAIL"        # OOM yok
    assert verdict(run_scenario("S7", recs, snaps("S7") + s7b(a_pid=(100, 101)), th), "S7") == "FAIL"    # a yeniden başladı
    assert verdict(run_scenario("S7", recs, snaps("S7") + s7b(b_nr=(0, 1)), th), "S7") == "FAIL"        # NRestarts değişti


# --- S1: tek örnek ve busy sonucu (D7 uyum maddesi 2; K3 olay günlüğü) ---

def s1_inputs(m=2, q=5, instance_of=lambda i: "a", outcome="busy", max_active=2, queue_outcome_503="queue_full",
              queue_wait_ms=1000.0, same_user_second=(409, "solve_in_progress")):
    """#408 merdiveni: 1, 2, m, m+q, m+q+2; her çözümün request_id'si ve uygulama olayı var."""
    recs, events, seq = [], {"a": {"events": [], "skipped_lines": 0}, "b": {"events": [], "skipped_lines": 0}}, 0
    for k in sorted({1, 2, m, m + q, m + q + 2}):
        for i in range(k):
            seq += 1
            rid = f"rid-s1-{seq:06d}"
            busy = i >= m + q
            qo = "immediate" if i < m else "queued" if not busy else queue_outcome_503
            recs.append(rec("S1", "solve", 503 if busy else 200, seq, concurrency=k, request_id=rid,
                            result_status=None if busy else "VALID", error_code="solver_busy" if busy else None))
            events[instance_of(seq)]["events"].append(
                {"event": "solve", "request_id": rid, "status": 503 if busy else 200,
                 "outcome": outcome if busy else "ok", "max_active": max_active, "queue_outcome": qo,
                 "queue_wait_ms": queue_wait_ms if qo == "queued" else 0.0})
    status, code = same_user_second
    recs += [rec("S1", "solve_same_user", 200, 800, concurrency=2, result_status="VALID", request_id="rid-s1-su-0"),
             rec("S1", "solve_same_user", status, 801, concurrency=2, error_code=code, request_id="rid-s1-su-1",
                 result_status="VALID" if status == 200 else None)]
    events["a"]["events"][:0] = [  # başa: merdivenin son olayı listenin sonunda kalır
        {"event": "solve", "request_id": "rid-s1-su-0", "status": 200, "outcome": "ok", "max_active": max_active,
         "queue_outcome": "immediate", "queue_wait_ms": 0.0},
        {"event": "solve", "request_id": "rid-s1-su-1", "status": status,
         "outcome": "user_limit" if status == 409 else "ok", "max_active": max_active,
         "queue_outcome": "user_limit" if status == 409 else "immediate", "queue_wait_ms": 0.0}]
    recs += [rec("S1", "health", 200, 900 + i, latency_ms=20.0) for i in range(20)]
    return recs, events


def test_s1_passes_when_ladder_hits_one_instance_with_busy_outcome():
    recs, app = s1_inputs()
    res = run_scenario("S1", recs, snaps("S1"), thresholds(), app=app)
    assert verdict(res, "S1") == "PASS", res["scenarios"]["S1"]["checks"]
    assert check_of(res, "S1", "k_top:single_instance_busy_outcome")["detail"]["instances"] == ["a"]


def test_s1_fails_when_top_step_is_split_across_instances():
    recs, app = s1_inputs(instance_of=lambda seq: "a" if seq % 2 else "b")
    res = run_scenario("S1", recs, snaps("S1"), thresholds(), app=app)
    assert check_of(res, "S1", "k_top:single_instance_busy_outcome")["verdict"] == "FAIL" and verdict(res, "S1") == "FAIL"


def test_s1_fails_when_503_is_not_busy_but_configuration_or_cap_mismatch():
    recs, app = s1_inputs(outcome="configuration")
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=app), "S1") == "FAIL"
    recs, app = s1_inputs(max_active=3)  # uygulamanın bildirdiği tavan eşikten (2) farklı
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=app), "S1") == "FAIL"
    recs, app = s1_inputs(queue_outcome_503="queue_timeout")  # en üst kademede 503 kuyruk dolu olmalı
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=app), "S1") == "FAIL"


def test_s1_queue_steps_require_queued_events_within_wait_limit():
    """#408: m < k ≤ m+q kademelerinde fazlalık sıraya girer ve bekleme queue_wait_s'yi aşmaz."""
    recs, app = s1_inputs()
    res = run_scenario("S1", recs, snaps("S1"), thresholds(), app=app)
    assert check_of(res, "S1", "k=7:queued")["verdict"] == "PASS"
    assert check_of(res, "S1", "k=7:queued")["detail"]["queued"] == 5
    recs, app = s1_inputs(queue_wait_ms=61000.0)
    res = run_scenario("S1", recs, snaps("S1"), thresholds(), app=app)
    assert check_of(res, "S1", "k=7:queued")["verdict"] == "FAIL" and verdict(res, "S1") == "FAIL"
    recs, app = s1_inputs()
    res = run_scenario("S1", recs, snaps("S1"), thresholds(queue_max=None), app=app)
    assert verdict(res, "S1") == "INCONCLUSIVE"


def test_s1_same_user_second_solve_must_be_user_limit_rejection():
    """#408: aynı kullanıcının eşzamanlı ikinci çözümü 409 solve_in_progress; 200 veya 503 FAIL."""
    for second in ((200, None), (503, "solver_busy")):
        recs, app = s1_inputs(same_user_second=second)
        res = run_scenario("S1", recs, snaps("S1"), thresholds(), app=app)
        assert check_of(res, "S1", "same_user_limit")["verdict"] == "FAIL" and verdict(res, "S1") == "FAIL"


def test_s1_without_app_events_or_request_ids_is_inconclusive():
    recs, app = s1_inputs()
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=None), "S1") == "INCONCLUSIVE"
    for r in recs:
        r["request_id"] = None
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=app), "S1") == "INCONCLUSIVE"


def test_s1_duplicate_request_id_in_app_events_is_inconclusive():
    recs, app = s1_inputs()
    app["b"]["events"].append(dict(app["a"]["events"][-1]))
    assert verdict(run_scenario("S1", recs, snaps("S1"), thresholds(), app=app), "S1") == "INCONCLUSIVE"


# --- nginx günlüğü (K3 qit_pilot biçimi) ---

LINE_OK = ('10.8.0.5 - ali [05/Dec/2026:21:00:01 +0300] "POST /v1/solve HTTP/1.1" 200 812 "-" "Mozilla/5.0 (X11; Linux)" '
           'rt=1.234 us=200 rid=aaaaaaaabbbbbbbbccccccccdddddddd')
LINE_429 = ('10.8.0.5 - veli [05/Dec/2026:21:00:02 +0300] "GET / HTTP/1.1" 429 162 "-" "curl/8" '
            'rt=0.000 us=- rid=eeeeeeeeffffffff0000000011111111')
LINE_FAILOVER = ('10.8.0.5 - ali [05/Dec/2026:21:00:03 +0300] "GET /ready HTTP/1.1" 200 40 "-" "k4" '
                 'rt=0.020 us=502, 200 rid=22222222333333334444444455555555')


def test_nginx_text_log_is_parsed_with_upstream_status_and_request_id(tmp_path):
    f = tmp_path / "access.log"
    f.write_text("\n".join([LINE_OK, LINE_429, LINE_FAILOVER]) + "\n", encoding="utf-8")
    rows = ak.parse_nginx_text(f)
    assert rows is not None and [r["status"] for r in rows] == [200, 429, 200]
    assert rows[0]["request_id"] == "aaaaaaaabbbbbbbbccccccccdddddddd" and rows[0]["request_time_s"] == 1.234
    assert rows[1]["upstream_status"] == "-" and rows[2]["upstream_status"] == "502, 200"
    assert rows[0]["remote_user"] == "ali"
    # 21:00:01 +0300 = 18:00:01 UTC
    assert rows[0]["time_epoch"] == 1796493601.0
    assert ak.parse_nginx_text(tmp_path / "yok.log") is None


def test_nginx_text_log_bad_line_is_fail_closed(tmp_path):
    f = tmp_path / "access.log"
    f.write_text(LINE_OK + "\nbu bir günlük satırı değil\n", encoding="utf-8")
    with pytest.raises(ValueError, match="access.log:2"):
        ak.parse_nginx_text(f)
    g = tmp_path / "access2.log"
    g.write_text(LINE_OK.replace("05/Dec/2026", "05/Xyz/2026") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="zaman damgası"):
        ak.parse_nginx_text(g)


def s3_recs(t0=1796493600.0):
    return [rec("S3", "page", 200, i, user=f"u{i:02d}", t_start_epoch=t0 + i * 0.1, latency_ms=100.0,
                source_address=f"10.80.0.{200 + i}", request_id=f"s3-rid-{i:02d}") for i in range(10)]


def s3_nginx(t0=1796493600.0):
    """S3 istemci kayıtlarının nginx satırları: `remote_addr` istemcinin `source_address`'i (#372)."""
    return [{"time_epoch": t0 + i * 0.1, "status": 200, "upstream_status": "200", "request_id": f"s3-rid-{i:02d}",
             "remote_addr": f"10.80.0.{200 + i}"} for i in range(10)]


def test_s3_attributes_nginx_rows_by_window_and_counts_only_nginx_origin_429():
    th = thresholds()
    inside = {"time_epoch": 1796493601.0, "status": 429, "upstream_status": "-", "request_id": "zzzzzzzz-nginx-429"}
    outside = {"time_epoch": 1796499999.0, "status": 429, "upstream_status": "-", "request_id": "zzzzzzzz-other-run"}
    app_429 = {"time_epoch": 1796493601.0, "status": 429, "upstream_status": "429", "request_id": "zzzzzzzz-app-429"}
    ok_row = {"time_epoch": 1796493601.0, "status": 200, "upstream_status": "200", "request_id": "zzzzzzzz-fine-200"}
    base = (s3_recs(), snaps("S3"), [])
    assert verdict(run_scenario("S3", base[0], base[1], th, nginx=s3_nginx() + [ok_row, outside, app_429]), "S3") == "PASS"
    assert verdict(run_scenario("S3", base[0], base[1], th, nginx=s3_nginx() + [ok_row, inside]), "S3") == "FAIL"
    # Aralık dışındaki satır senaryoya atfedilmediği için tek başına satır yok → INCONCLUSIVE.
    assert verdict(run_scenario("S3", base[0], base[1], th, nginx=[outside]), "S3") == "INCONCLUSIVE"


def test_s3_attributes_by_request_id_even_without_clock_agreement():
    recs = s3_recs()
    recs[0]["request_id"] = "aaaaaaaabbbbbbbbccccccccdddddddd"
    row = {"time_epoch": 1.0, "status": 200, "upstream_status": "200", "request_id": "aaaaaaaabbbbbbbbccccccccdddddddd"}
    assert ak.nginx_rows_for_scenario([row], recs, "S3") == [row]
    assert ak.nginx_rows_for_scenario([row], recs, "S1") == [row]  # kimlik eşleşmesi senaryodan bağımsız atıf
    assert ak.nginx_rows_for_scenario([{"scenario": "S9", "status": 429, "upstream_status": "-"}], recs, "S3") == []


# --- uygulama olay günlüğü ve eşleştirme ---

def test_read_app_events_skips_non_event_lines_and_counts_them(tmp_path):
    d = tmp_path / "server"
    d.mkdir()
    (d / "app_events_a.jsonl").write_text(
        'INFO:     Uvicorn running\n{"event":"solve","request_id":"rid-a-000001","status":200}\n'
        '{"event":"ready_state","status":"ready"}\n{bozuk json\n\n{"no_event": 1}\n', encoding="utf-8")
    (d / "cgroup.jsonl").write_text("{}\n", encoding="utf-8")  # örnek günlüğü değil, okunmaz
    got = ak.read_app_events(d)
    assert got is not None and list(got) == ["a"]
    assert [e["event"] for e in got["a"]["events"]] == ["solve", "ready_state"] and got["a"]["skipped_lines"] == 3
    assert ak.read_app_events(tmp_path / "yok") is None


def test_correlate_matches_client_nginx_and_app_by_request_id():
    recs, app = s1_inputs()
    nginx = [{"request_id": r["request_id"], "status": r["http_status"], "upstream_status": "x"} for r in recs
             if r.get("request_id")]
    recs[0]["http_status"] = 500  # istemci ile uygulama olayı arasında durum farkı
    out = ak.correlate(recs, nginx, app)
    assert out["solve_records"] == out["solve_matched_in_app_events"] == len(nginx)
    assert out["client_matched_in_nginx"] == len(nginx) and out["solve_by_instance"] == {"a": len(nginx)}
    assert out["solve_status_mismatch_seq"] == [recs[0]["seq"]]
    assert ak.correlate(recs, None, None)["solve_matched_in_app_events"] is None


# --- S10: RTO = yeni çözüm isteğinin başarısı (D7) ---

def s10(solves, rto=30, lost=1):
    th = thresholds(s10_rto_s=rto, s10_expected_lost_sessions_max=5)
    events = [{"scenario": "S10", "kind": k, "value": v}
              for k, v in (("fault_injected_epoch", 100.0), ("fault_instance", "a"), ("lost_sessions", lost),
                           ("alarm_fired", True))]
    recs = solves + [rec("S10", "other_instance", 200, 99)]
    restart = [{"scenario": "S10", "kind": "sample", "instance": "a", "t_epoch": t, "main_pid": pid, "nrestarts": nr}
               for t, pid, nr in ((95.0, 10, 0), (105.0, 11, 1))]
    return run_scenario("S10", recs, snaps("S10") + restart, th, events=events)


def test_s10_rto_measures_a_successful_new_solve_not_health():
    ok = s10([rec("S10", "recovery_solve", 200, 1, t_start_epoch=110.0, latency_ms=4000.0, result_status="VALID")])
    assert check_of(ok, "S10", "rto")["detail"]["value"] == pytest.approx(14.0) and verdict(ok, "S10") == "PASS"
    late = s10([rec("S10", "recovery_solve", 200, 1, t_start_epoch=125.0, latency_ms=8000.0, result_status="VALID")])
    assert check_of(late, "S10", "rto")["verdict"] == "FAIL"                                   # 33 s > 30 s
    failing = s10([rec("S10", "recovery_solve", 503, 1, t_start_epoch=105.0, error_code="solver_busy")])
    assert check_of(failing, "S10", "rto")["verdict"] == "FAIL"                                # başarılı çözüm hiç yok
    before = s10([rec("S10", "recovery_solve", 200, 1, t_start_epoch=90.0, result_status="VALID")])
    assert check_of(before, "S10", "rto")["verdict"] == "FAIL"                                 # arızadan önceki istek sayılmaz


def test_s10_health_only_evidence_is_inconclusive():
    res = s10([rec("S10", "health", 200, 1, t_start_epoch=101.0)])
    assert check_of(res, "S10", "rto")["verdict"] == "INCONCLUSIVE" and verdict(res, "S10") == "INCONCLUSIVE"


# --- S11: LLM veri onayı (K2) ve tavan (K3: 503 LLM_BUSY) ---

def interp(seq, status, consent, sent=None, phase="llm_load", **kw):
    return rec("S11", "interpret", status, seq, phase=phase, llm_data_consent=consent, data_sent_to_provider=sent, **kw)


def s11(interprets, **th_over):
    base = [rec("S11", "health", 200, 1, phase="llm_load"),
            rec("S11", "interpret", 502, 2, phase="provider_outage", error_code="PROVIDER_FAILURE", llm_data_consent=False),
            rec("S11", "solve", 200, 3, phase="provider_outage", result_status="VALID")]
    # S11 pilotta kapsam dışıdır (#366); mantığı LLM yeniden açılırsa diye kapsam boşaltılarak sınanır.
    th = thresholds(s11_llm_cap_reject_status=503, out_of_scope_scenarios={}, **th_over)
    return run_scenario("S11", base + interprets, snaps("S11"), th)


def cap_ok(seq=40):
    return interp(seq, 503, False, phase="llm_cap", error_code="LLM_BUSY")


def test_s11_consent_checks_pass_when_declared_and_never_leaked():
    res = s11([interp(10, 200, False, False), interp(11, 200, True, True), interp(12, 200, True, False), cap_ok()])
    assert check_of(res, "S11", "llm_consent_declared")["verdict"] == "PASS"
    assert check_of(res, "S11", "llm_consent_no_leak")["verdict"] == "PASS" and verdict(res, "S11") == "PASS"


def test_s11_leak_without_consent_is_fail_and_undeclared_is_inconclusive():
    leak = s11([interp(10, 200, False, True), cap_ok()])
    assert check_of(leak, "S11", "llm_consent_no_leak")["verdict"] == "FAIL" and verdict(leak, "S11") == "FAIL"
    none_declared = s11([interp(10, 200, None, False), cap_ok()])
    assert check_of(none_declared, "S11", "llm_consent_declared")["verdict"] == "INCONCLUSIVE"
    # Onaysız bildirim yoksa ve yanıt da `data_sent_to_provider` taşımıyorsa kanıt yok.
    silent = s11([interp(10, 200, False, None), cap_ok()])
    assert check_of(silent, "S11", "llm_consent_no_leak")["verdict"] == "INCONCLUSIVE"
    only_errors = s11([cap_ok()])  # 200 yanıtlı interpret yok → sızıntı denetimi için kanıt yok
    assert check_of(only_errors, "S11", "llm_consent_no_leak")["verdict"] == "INCONCLUSIVE"


def test_s11_cap_error_code_is_enforced_only_when_threshold_set():
    wrong = [interp(10, 200, False, False), interp(41, 503, False, phase="llm_cap", error_code="SOLVER_BUSY")]
    assert check_of(s11(wrong), "S11", "llm_cap")["verdict"] == "PASS"                       # yalnız durum kodu
    strict = s11(wrong, s11_llm_cap_reject_error_code="LLM_BUSY")
    assert check_of(strict, "S11", "llm_cap")["verdict"] == "FAIL"
    assert check_of(s11([interp(10, 200, False, False), cap_ok()], s11_llm_cap_reject_error_code="LLM_BUSY"),
                    "S11", "llm_cap")["verdict"] == "PASS"


# --- CLI: iki nginx kaynağı, app olayları, çıktı ---

def write_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def make_run_dir(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    recs, app = s1_inputs()
    write_jsonl(run / "client" / "requests.jsonl", S0_RECS + recs)
    write_jsonl(run / "server" / "cgroup.jsonl", snaps("S0") + snaps("S1"))
    write_jsonl(run / "operator" / "events.jsonl", S0_EVENTS)
    for inst, blob in app.items():
        (run / "server" / f"app_events_{inst}.jsonl").write_text(
            "INFO: gürültü\n" + "\n".join(json.dumps(e) for e in blob["events"]) + "\n", encoding="utf-8")
    return run


def test_analyze_cli_uses_app_events_text_nginx_and_records_hashes(tmp_path, capsys):
    run = make_run_dir(tmp_path)
    (run / "nginx").mkdir()
    (run / "nginx" / "access.log").write_text(LINE_OK + "\n", encoding="utf-8")
    th = tmp_path / "th.json"
    th.write_text(json.dumps(thresholds()), encoding="utf-8")
    assert ak.main(["--run-dir", str(run), "--thresholds", str(th)]) == 0
    verdicts = json.loads((run / "derived" / "verdicts.json").read_text(encoding="utf-8"))
    assert verdicts["scenarios"]["S1"]["verdict"] == "PASS"
    assert verdicts["correlation"]["app_events_by_instance"]["a"] > 0 and verdicts["correlation"]["nginx_rows"] == 1
    assert verdicts["correlation"]["app_skipped_lines"]["a"] == 1
    assert set(verdicts["inputs_sha256"]["app_events"]) == {"a", "b"} and verdicts["inputs_sha256"]["nginx"]
    assert verdicts["overall"] == "INCONCLUSIVE"  # S2–S11 koşulmadı


def test_analyze_cli_refuses_two_nginx_sources(tmp_path, capsys):
    run = make_run_dir(tmp_path)
    (run / "nginx").mkdir()
    (run / "nginx" / "access.log").write_text(LINE_OK + "\n", encoding="utf-8")
    write_jsonl(run / "nginx" / "access_k4.jsonl", [{"status": 200, "upstream_status": "200"}])
    th = tmp_path / "th.json"
    th.write_text(json.dumps(thresholds()), encoding="utf-8")
    assert ak.main(["--run-dir", str(run), "--thresholds", str(th)]) == 2
    assert "birlikte" in capsys.readouterr().err and not (run / "derived").exists()


def test_draft_thresholds_carry_owner_decisions_and_stay_unsealed():
    th = json.loads((K4_DOCS / "thresholds.draft.json").read_text(encoding="utf-8"))
    assert th["status"] == "DRAFT — NOT SEALED" and th["instances"] == ["a", "b"]
    # Sahip kararları 7 Aralık 2026 (#372 yorumu 7490430336; #364, #366).
    assert (th["s2_queue_wait_p95_s"], th["solve_time_limit_s"], th["solver_timeout_s"]) == (30, 20, 30)
    assert th["s10_expected_lost_sessions_max"] == 7
    assert (th["rollback_outage_s_max"], th["rollback_recovery_s_max"]) == (30, 300)
    assert th["s4_reject_statuses"] == [409]
    # Pilotta LLM kapalı: S11 kapsam dışı, tavan eşikleri boş kalır.
    assert list(th["out_of_scope_scenarios"]) == ["S11"]
    assert th["s11_llm_cap_reject_status"] is None and th["s11_llm_cap_reject_error_code"] is None


def test_s4_reject_status_matches_k2_snapshot_error_default():
    from qit_solver.business.production_v2_snapshots import SnapshotError
    th = json.loads((K4_DOCS / "thresholds.draft.json").read_text(encoding="utf-8"))
    for code in ("PREVIEW_OWNER_MISMATCH", "APPROVAL_OWNER_MISMATCH", "APPROVAL_NOT_FOUND"):
        assert SnapshotError(code).status in th["s4_reject_statuses"], code


def test_out_of_scope_scenario_is_not_evaluated_and_does_not_block_overall():
    th = thresholds()
    records = [rec("S11", "interpret", 500, phase="llm_cap")]
    result = ak.analyze(records, [], [], [], th)
    s11 = result["scenarios"]["S11"]
    assert s11["verdict"] == "OUT_OF_SCOPE" and s11["checks"] == [] and s11["records"] == 1
    with pytest.raises(ValueError):
        ak.analyze([], [], [], [], thresholds(out_of_scope_scenarios={"S0": "x"}))


# ---------------------------------------------------------------------------------------
# k4_rollback_probe
# ---------------------------------------------------------------------------------------

class FakeClock:
    """Sahte monotonik ve duvar saati; `sleep` saati ilerletir. Yoklama başına `latency` kadar süre geçer."""

    def __init__(self, start=1000.0):
        self.t = start
        self.slept: List[float] = []

    def clock(self):
        return self.t

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds


class ReadyTransport:
    """`/ready` yanıtlarını sırayla döner; her çağrı 0,05 s sürer. Liste bitince sonuncuyu tekrarlar."""

    def __init__(self, fake: FakeClock, statuses, *, body=None):
        self.fake, self.statuses, self.calls, self.body = fake, list(statuses), [], body

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body, "timeout": timeout})
        self.fake.t += 0.05
        st = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if st == "timeout":
            raise rk.ClientAbort()
        if st == "reset":
            raise ConnectionResetError()
        payload = self.body or {"status": "ready" if st == 200 else "not_ready", "saturated": False,
                                "checks": {"solver_spawn": st == 200}}
        return st, [("X-Request-ID", f"rb-{len(self.calls):08d}")], json.dumps(payload).encode()


def probe_argv(tmp_path: Path, *extra) -> List[str]:
    return ["probe", "--ready-url", "https://k4.test/ready", "--out-dir", str(tmp_path / "rb"), "--duration-s", "4",
            *extra]


def test_probe_dry_run_is_default_opens_no_network_and_writes_nothing(tmp_path, no_network, capsys):
    assert rp.main(probe_argv(tmp_path), environ={}) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "DRY_RUN" and out["network"] == "NOT_OPENED" and out["planned_polls"] == 5
    assert not (tmp_path / "rb").exists()
    assert rp.main(probe_argv(tmp_path, "--dry-run"), environ={}) == 0
    assert rp.main(["mark", "--out-dir", str(tmp_path / "rb"), "decision", "--dry-run"], environ={}) == 0
    assert not (tmp_path / "rb").exists()


@pytest.mark.parametrize("extra, env, why", [
    (["--authorize-run"], ENV_PROBE, "--confirm-real-run"),
    (["--authorize-run", "--confirm-real-run"], {}, rp.REAL_RUN_ENV_KEY),
    (["--authorize-run", "--confirm-real-run"], {rp.REAL_RUN_ENV_KEY: "yes"}, rp.REAL_RUN_ENV_KEY),
])
def test_probe_real_run_refused_without_gates(tmp_path, capsys, extra, env, why):
    fake = FakeClock()
    transport = ReadyTransport(fake, [200])
    assert rp.main(probe_argv(tmp_path, *extra), transport=transport, environ=env) == 2
    assert why in capsys.readouterr().err and not transport.calls and not (tmp_path / "rb").exists()


def test_probe_real_run_refused_for_plain_http(tmp_path, capsys):
    argv = ["probe", "--ready-url", "http://k4.test/ready", "--out-dir", str(tmp_path / "rb"), "--duration-s", "4",
            "--authorize-run", "--confirm-real-run"]
    assert rp.main(argv, transport=ReadyTransport(FakeClock(), [200]), environ=ENV_PROBE) == 2
    assert "https://" in capsys.readouterr().err


def authorized(tmp_path: Path, fake: FakeClock, transport, *extra) -> int:
    return rp.main(probe_argv(tmp_path, "--authorize-run", "--confirm-real-run", *extra), transport=transport,
                   environ=ENV_PROBE, clock=fake.clock, now=fake.now, sleep=fake.sleep)


def read_polls(tmp_path: Path) -> List[Dict[str, Any]]:
    return [json.loads(x) for x in (tmp_path / "rb" / "poll.jsonl").read_text(encoding="utf-8").splitlines()]


def test_probe_polls_every_second_and_records_only_whitelisted_fields(tmp_path, capsys):
    fake = FakeClock()
    body = {"status": "ready", "saturated": True, "checks": {"solver_spawn": True}, "version": "N+1", "pid": 4242}
    transport = ReadyTransport(fake, [200, 503, "timeout", "reset", 200])
    assert authorized(tmp_path, fake, transport) == 0
    polls = read_polls(tmp_path)
    assert len(polls) == 5 and [p["seq"] for p in polls] == [1, 2, 3, 4, 5]
    assert [p["http_status"] for p in polls] == [200, 503, None, None, 200]
    assert [p["client_error"] for p in polls] == [None, None, "CLIENT_TIMEOUT", "ConnectionResetError", None]
    assert [p["up"] for p in polls] == [True, False, False, False, True]
    assert polls[0]["ready_status"] == "ready" and polls[1]["ready_status"] == "not_ready"
    # Sabit ritim: yoklama süresi aralıktan düşülür (1 − 0,05 s uyku), kayma birikmez.
    assert fake.slept and all(s == pytest.approx(0.95) for s in fake.slept)
    assert all(c["method"] == "GET" and c["body"] is None for c in transport.calls)

    # Yanıt gövdesindeki sürüm/pid gibi alanlar kayda girmez.
    fake2 = FakeClock()
    out2 = tmp_path / "second"
    t2 = ReadyTransport(fake2, [200], body=body)
    rc = rp.main(["probe", "--ready-url", "https://k4.test/ready", "--out-dir", str(out2), "--duration-s", "1",
                  "--authorize-run", "--confirm-real-run"], transport=t2, environ=ENV_PROBE, clock=fake2.clock,
                 now=fake2.now, sleep=fake2.sleep)
    assert rc == 0
    text = (out2 / "poll.jsonl").read_text(encoding="utf-8")
    assert "N+1" not in text and "4242" not in text and "solver_spawn" not in text
    assert json.loads(text.splitlines()[0])["saturated"] is True


def test_probe_stops_on_stop_file_and_never_reuses_poll_file(tmp_path, capsys):
    fake = FakeClock()
    stop = tmp_path / "STOP"

    class StopAfterThree(ReadyTransport):
        def __call__(self, *a, **k):
            if len(self.calls) == 2:
                stop.write_text("")
            return super().__call__(*a, **k)

    assert authorized(tmp_path, fake, StopAfterThree(fake, [200]), "--duration-s", "3600", "--stop-file", str(stop)) == 0
    # `--duration-s` iki kez verildi: argparse son değeri alır (3600); süreyi stop dosyası keser.
    assert len(read_polls(tmp_path)) == 3
    assert authorized(tmp_path, FakeClock(), ReadyTransport(FakeClock(), [200])) == 2
    assert "poll.jsonl zaten var" in capsys.readouterr().err


def test_probe_with_credentials_sends_basic_auth_but_never_records_it(tmp_path):
    fake = FakeClock()
    transport = ReadyTransport(fake, [200])
    assert authorized(tmp_path, fake, transport, "--alias", "u01", "--credentials-file", str(creds_file(tmp_path))) == 0
    assert transport.calls[0]["headers"]["Authorization"].startswith("Basic ")
    blob = (tmp_path / "rb" / "poll.jsonl").read_text(encoding="utf-8")
    for secret in (SECRET_PASS, CREDS["u01"]["username"], "Basic "):
        assert secret not in blob


def test_probe_alias_without_credentials_is_refused(tmp_path, capsys):
    assert authorized(tmp_path, FakeClock(), ReadyTransport(FakeClock(), [200]), "--alias", "yok",
                      "--credentials-file", str(creds_file(tmp_path))) == 2
    assert "kimlik bilgisi yok" in capsys.readouterr().err


# --- mark ---

def test_mark_appends_decision_and_free_form_step_names(tmp_path, capsys):
    out = str(tmp_path / "rb")
    clock = iter([10.0, 11.0, 12.0, 13.0])
    for argv in (["decision"], ["step_start", "--name", "k3.geri_don:adim-1"], ["step_end", "--name", "k3.geri_don:adim-1"],
                 ["note", "--name", "serbest"]):
        assert rp.main(["mark", "--out-dir", out, *argv], now=lambda: next(clock)) == 0
    marks = [json.loads(x) for x in (tmp_path / "rb" / "marks.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [m["kind"] for m in marks] == ["decision", "step_start", "step_end", "note"]
    assert [m["t_epoch"] for m in marks] == [10.0, 11.0, 12.0, 13.0] and marks[0]["name"] is None
    assert marks[1]["name"] == "k3.geri_don:adim-1" and marks[0]["t_utc"].endswith("Z")


@pytest.mark.parametrize("argv", [["step_start"], ["step_end", "--name", ""], ["step_start", "--name", "boşluk var"],
                                  ["decision", "--name", "x" * 65], ["step_start", "--name", "../etc"]])
def test_mark_rejects_missing_or_unsafe_names(tmp_path, argv, capsys):
    assert rp.main(["mark", "--out-dir", str(tmp_path / "rb"), *argv]) == 2
    assert not (tmp_path / "rb").exists()


# --- summarize ---

def poll(t, status=200, **kw):
    return {"schema": rp.POLL_SCHEMA, "seq": int(t), "t_epoch": float(t), "http_status": status,
            "up": status == 200, "ready_status": "ready" if status == 200 else None, **kw}


def timeline(polls, marks, **th):
    thr = {"rollback_recovery_s_max": 300, "rollback_outage_s_max": 30, **th}
    return rp.summarize(polls, marks, thr)


def decision(t):
    return {"kind": "decision", "name": None, "t_epoch": float(t)}


def step(kind, name, t):
    return {"kind": kind, "name": name, "t_epoch": float(t)}


def good_polls():
    """0–19 s hazır, 20–34 s kapalı (N+1 bozuk, geri dönüş sürüyor), 35 s'den sonra hazır."""
    return [poll(t, 503 if 20 <= t < 35 else 200) for t in range(0, 60)]


def test_summarize_passes_with_outage_and_recovery_inside_limits():
    marks = [decision(21), step("step_start", "geri-yukle", 22), step("step_end", "geri-yukle", 34),
             step("step_start", "duman", 40), step("step_end", "duman", 45)]
    res = timeline(good_polls(), marks, rollback_outage_s_max=20, rollback_recovery_s_max=60)
    assert res["verdict"] == "PASS", res["checks"]
    assert [(s["name"], s["duration_s"]) for s in res["steps"]] == [("geri-yukle", 12.0), ("duman", 5.0)]
    (outage,) = res["outages"]
    assert outage["first_down_epoch"] == 20 and outage["recovered_epoch"] == 35
    assert outage["upper_bound_s"] == 16.0 and outage["observed_s"] == 15.0   # üst sınır: son 200 (19 s) → ilk 200 (35 s)
    rec = next(c for c in res["checks"] if c["check"] == "recovery_from_decision_s")
    assert rec["detail"]["recovery_s"] == 14.0                                # 21 s karar → 35 s kalıcı 200


def test_summarize_threshold_breaches_fail_and_use_the_conservative_bound():
    marks = [decision(21)]
    outage_fail = timeline(good_polls(), marks, rollback_outage_s_max=15)     # üst sınır 16 s > 15 s
    assert next(c for c in outage_fail["checks"] if c["check"] == "outage_s")["verdict"] == "FAIL"
    assert outage_fail["verdict"] == "FAIL"
    recovery_fail = timeline(good_polls(), marks, rollback_recovery_s_max=10)  # 14 s > 10 s
    assert next(c for c in recovery_fail["checks"] if c["check"] == "recovery_from_decision_s")["verdict"] == "FAIL"


def test_summarize_null_thresholds_or_missing_measurements_are_inconclusive_never_pass():
    marks = [decision(21)]
    nulls = rp.summarize(good_polls(), marks, {"rollback_recovery_s_max": None, "rollback_outage_s_max": None})
    assert {c["check"]: c["verdict"] for c in nulls["checks"]}["outage_s"] == "INCONCLUSIVE"
    assert nulls["verdict"] == "INCONCLUSIVE"
    assert timeline([], marks)["verdict"] == "INCONCLUSIVE"
    assert timeline(good_polls(), [])["verdict"] == "INCONCLUSIVE"                       # karar işareti yok
    assert timeline(good_polls(), [decision(21), decision(22)])["verdict"] == "INCONCLUSIVE"  # belirsiz karar anı
    assert timeline(good_polls(), None)["verdict"] == "INCONCLUSIVE"


def test_summarize_poller_gap_makes_continuity_inconclusive():
    polls = [p for p in good_polls() if not (30 <= p["t_epoch"] <= 40)]   # yoklayıcı 11 s sustu
    res = timeline(polls, [decision(21)])
    cont = next(c for c in res["checks"] if c["check"] == "poll_continuity")
    assert cont["verdict"] == "INCONCLUSIVE" and res["unobserved_gaps"][0]["gap_s"] > 3
    assert res["verdict"] != "PASS"


def test_summarize_service_never_returns():
    polls = [poll(t, 503 if t >= 20 else 200) for t in range(0, 400)]
    res = timeline(polls, [decision(21)], rollback_recovery_s_max=300)
    rec = next(c for c in res["checks"] if c["check"] == "recovery_from_decision_s")
    assert rec["verdict"] == "FAIL" and rec["detail"]["recovered"] is False       # 378 s gözlendi > 300 s
    assert res["outages"][-1]["recovered"] is False
    short = timeline([poll(t, 503 if t >= 20 else 200) for t in range(0, 60)], [decision(21)])
    assert next(c for c in short["checks"] if c["check"] == "recovery_from_decision_s")["verdict"] == "INCONCLUSIVE"


def test_summarize_ready_already_up_at_decision_counts_zero_and_degraded_is_up():
    polls = [poll(t, 200, ready_status="degraded" if t % 2 else "ready") for t in range(0, 30)]
    res = timeline(polls, [decision(10)])
    assert next(c for c in res["checks"] if c["check"] == "recovery_from_decision_s")["detail"]["recovery_s"] == 0.0
    assert res["degraded_polls"] == 15 and res["outages"] == []


def test_summarize_step_pairing_problems_and_expected_steps():
    marks = [decision(21), step("step_start", "a", 22), step("step_start", "a", 23), step("step_end", "b", 24),
             step("step_start", "c", 25)]
    res = timeline(good_polls(), marks)
    pairs = next(c for c in res["checks"] if c["check"] == "step_pairs")
    assert pairs["verdict"] == "FAIL" and len(res["step_problems"]) == 4
    full = [decision(21), step("step_start", "x", 22), step("step_end", "x", 30)]
    got = rp.summarize(good_polls(), full, {"rollback_recovery_s_max": 60, "rollback_outage_s_max": 20},
                       expected_steps=["x", "yok"])
    assert next(c for c in got["checks"] if c["check"] == "expected_steps")["detail"]["absent"] == ["yok"]
    assert got["verdict"] == "INCONCLUSIVE"


def test_summarize_cli_writes_timeline_once_and_dry_run_writes_nothing(tmp_path, capsys):
    rb = tmp_path / "rb"
    rb.mkdir()
    (rb / "poll.jsonl").write_text("\n".join(json.dumps(p) for p in good_polls()) + "\n", encoding="utf-8")
    (rb / "marks.jsonl").write_text(json.dumps(decision(21)) + "\n", encoding="utf-8")
    th = tmp_path / "th.json"
    th.write_text(json.dumps({"rollback_recovery_s_max": 60, "rollback_outage_s_max": 20}), encoding="utf-8")
    base = ["summarize", "--out-dir", str(rb), "--thresholds", str(th)]
    assert rp.main(base + ["--dry-run"]) == 0 and not (rb / "timeline.json").exists()
    assert rp.main(base) == 0
    data = json.loads((rb / "timeline.json").read_text(encoding="utf-8"))
    assert data["schema"] == rp.TIMELINE_SCHEMA and data["verdict"] == "PASS"
    assert rp.main(base) == 2 and "ezilmez" in capsys.readouterr().err


def test_summarize_cli_fails_closed_on_corrupt_poll_file(tmp_path, capsys):
    rb = tmp_path / "rb"
    rb.mkdir()
    (rb / "poll.jsonl").write_text("{bozuk\n", encoding="utf-8")
    th = tmp_path / "th.json"
    th.write_text("{}", encoding="utf-8")
    assert rp.main(["summarize", "--out-dir", str(rb), "--thresholds", str(th)]) == 2
    assert not (rb / "timeline.json").exists()


def test_probe_script_runs_under_isolated_python_from_its_own_path(tmp_path):
    """`python3 -I scripts/k4_rollback_probe.py` (git guard biçimi): -I betik dizinini yola koymaz."""
    import subprocess
    script = REPO / "scripts" / "k4_rollback_probe.py"
    res = subprocess.run(["/usr/bin/python3", "-I", str(script), "probe", "--ready-url", "https://k4.test/ready",
                          "--out-dir", str(tmp_path / "rb"), "--duration-s", "3", "--dry-run"],
                         capture_output=True, text=True, timeout=30, check=False)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout)["network"] == "NOT_OPENED" and not (tmp_path / "rb").exists()


# ---------------------------------------------------------------------------------------
# Protokol metni
# ---------------------------------------------------------------------------------------

def test_protocol_matches_two_instance_unix_socket_deployment_and_stays_a_draft():
    text = PROTOCOL.read_text(encoding="utf-8")
    assert "DRAFT — NOT SEALED" in text
    # D7 uygulama biçimi: iki Unix soketi. Eski ifade yalnız "Uygulama biçimi notu" içinde alıntı olarak kalır.
    assert text.count("ayrı `127.0.0.1` portu") == 1 and "Uygulama biçimi notu (PR #396)" in text
    assert "/run/qit/a/qit.sock" in text and "/run/qit/b/qit.sock" in text
    assert "qit-pilot@a.service" in text and "hash $remote_user consistent" in text
    assert "scripts/k4_rollback_probe.py" in text and "llm_data_consent" in text and "/ready" in text
    assert "recovery_solve" in text and "app_events_<örnek>.jsonl" in text
    assert "mühürde hesaplanacak" in text and "Mühürlenmedi" in text  # SHA'lar yazılmadı, mühür yok
    # Sahip kararları (§0) değişmedi: değerler aynı.
    for needle in ("**10 kullanıcı**", "RTO ≤ 30 s", "`QIT_HTTP_SOLVER_MAX_ACTIVE=2`", "`s7b_required` = `true`", "ayrı ve açık onay"):
        assert needle in text, needle
