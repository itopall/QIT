"""K3 (#364) kalan /ready kalemleri: LLM (ayrı alan, hazırlığı düşürmez) ve HA (küme özeti, süre bütçesi).

LLM: ``/ready`` gövdesindeki ``llm`` alanı ``status``u ve ``checks``i etkilemez; ``interpret`` olayı; hata penceresi.
HA: ``qit-healthcheck.sh`` küme alarmları (``ha.down``, ``ha.partial``), ``llm`` uyarısı ve askıdaki alarm
kanalının 50 sn sınırını aşamaması (süre bütçesi, PR #402 açık riski).
"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from qit_solver import api, observability
from qit_solver.llm_interpreter import PROVIDERS, register_provider
from test_k1_interpret_event_loop import RA_DATA, RA_TEXT, FakeProvider, proposal
from test_k3_ops_alerting_logging_release import (  # noqa: F401 (fixture'lar)
    ALERT, _base_env, _keys, _run, _write_exec, fake_bin, health,
)
from test_k3_ready_and_event_log import _Events, _probe, events, isolated  # noqa: F401 (fixture'lar)

REQUEST_ID = "req-llm-0001"
BODY = {"text": RA_TEXT, "data": RA_DATA, "interpreter": "llm", "provider": "fake"}


@pytest.fixture
def client():
    return TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.fixture
def llm_provider(monkeypatch):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "fake")
    original = dict(PROVIDERS)
    holder = {"provider": FakeProvider(output=proposal())}

    class Switch:
        def generate_problem_proposal(self, text, data):
            return holder["provider"].generate_problem_proposal(text, data)

    register_provider("fake", Switch())
    yield holder
    PROVIDERS.clear()
    PROVIDERS.update(original)
    assert api.llm_capacity.active == 0


def _no_llm(monkeypatch):
    monkeypatch.setattr(api, "configured_llm_providers", lambda: [])


# ==============================================================================
# 1. /ready: llm alanı ayrıdır ve hazırlığı etkilemez
# ==============================================================================

def test_ready_llm_disabled_when_no_provider_and_service_stays_ready(monkeypatch, client):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    _no_llm(monkeypatch)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["llm"] == "disabled" and response.json()["status"] == "ready"
    assert response.json()["checks"] == {"solver_config": True, "solver_spawn": True, "memory": True, "disk": True}


def test_ready_llm_ok_when_provider_configured(monkeypatch, client, llm_provider):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    assert client.get("/ready").json()["llm"] == "ok"


def test_ready_llm_degraded_does_not_change_status_checks_or_http_code(monkeypatch, client, llm_provider):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    llm_provider["provider"] = FakeProvider(error=RuntimeError("quota exceeded for sk-secret"))
    for _ in range(observability.LLM_MIN_SAMPLES):
        assert client.post("/v1/interpret", json=BODY).status_code == 502
    response = client.get("/ready")
    body = response.json()
    assert response.status_code == 200
    assert body["llm"] == "degraded"
    assert body["status"] == "ready" and body["saturated"] is False
    assert all(body["checks"].values()) and "llm" not in body["checks"]
    assert set(body) == {"status", "saturated", "queue_full", "checks", "llm"}  # queue_full: #408
    assert "quota" not in response.text and "sk-secret" not in response.text  # hata iletisi sızmaz


def test_ready_llm_degraded_and_solver_not_ready_are_independent(monkeypatch, client, llm_provider):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(False))
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready" and response.json()["llm"] == "ok"


def test_llm_window_needs_min_samples_and_forgets_old_calls(monkeypatch):
    providers = lambda: ["fake"]  # noqa: E731
    for _ in range(observability.LLM_MIN_SAMPLES - 1):
        observability.record_llm_provider_result(True)
    assert observability.llm_state(providers) == "ok"  # örnek yetersiz
    observability.record_llm_provider_result(True)
    assert observability.llm_state(providers) == "degraded"
    # Pencere dışındaki çağrılar sayılmaz.
    observability._llm_calls.clear()
    stale = time.monotonic() - observability.LLM_WINDOW_SECONDS - 5
    observability._llm_calls.extend((stale, True) for _ in range(20))
    assert observability.llm_state(providers) == "ok"


def test_llm_recovers_when_successes_dilute_the_failure_ratio():
    providers = lambda: ["fake"]  # noqa: E731
    for _ in range(6):
        observability.record_llm_provider_result(True)
    assert observability.llm_state(providers) == "degraded"
    for _ in range(7):
        observability.record_llm_provider_result(False)
    assert observability.llm_state(providers) == "ok"  # 6/13 < 0.5


def test_llm_state_provider_lookup_error_is_disabled_not_a_crash():
    def boom():
        raise RuntimeError("no")

    assert observability.llm_state(boom) == "disabled"


def test_ready_state_event_is_written_again_when_only_llm_state_changes(monkeypatch, client, events, llm_provider):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    client.get("/ready")
    client.get("/ready")
    assert [r["llm"] for r in events.records("ready_state")] == ["ok"]
    for _ in range(observability.LLM_MIN_SAMPLES):
        observability.record_llm_provider_result(True)
    client.get("/ready")
    assert [r["llm"] for r in events.records("ready_state")] == ["ok", "degraded"]


# ==============================================================================
# 2. interpret olayı ve hangi sonuçların sağlayıcı hatası sayıldığı
# ==============================================================================

def test_interpret_event_ok_has_labels_only(client, events, llm_provider):
    response = client.post("/v1/interpret", json=BODY, headers={"X-Request-ID": REQUEST_ID})
    assert response.status_code == 200
    (record,) = events.records("interpret")
    assert set(record) == {"event", "ts", "request_id", "route", "provider", "outcome", "status", "duration_ms",
                           "active", "max_active", "user_hash"}
    assert record["request_id"] == REQUEST_ID and record["route"] == "/v1/interpret"
    assert record["provider"] == "fake" and record["outcome"] == "ok" and record["status"] == 200
    assert record["max_active"] == api._llm_max_active() and record["active"] == 0
    assert RA_TEXT not in "\n".join(events.lines) and "cost_matrix" not in "\n".join(events.lines)


def test_interpret_event_provider_failure_has_code_not_message(client, events, llm_provider):
    llm_provider["provider"] = FakeProvider(error=RuntimeError("quota exceeded for sk-secret"))
    assert client.post("/v1/interpret", json=BODY).status_code == 502
    (record,) = events.records("interpret")
    assert record["outcome"] == "provider_failure" and record["status"] == 502
    assert "quota" not in "\n".join(events.lines) and "sk-secret" not in "\n".join(events.lines)


def test_only_provider_side_failures_enter_the_failure_window(client, llm_provider):
    # Sağlayıcı alanı zaten doğrulama tarafından reddedilen öneri: sağlayıcı ayakta, hata sayılmaz.
    bad = proposal() | {"proposed_family": "no_such_family"}
    llm_provider["provider"] = FakeProvider(output=bad)
    assert client.post("/v1/interpret", json=BODY).status_code == 422
    # Kullanıcı girdisi hatası da sayılmaz.
    assert client.post("/v1/interpret", json=BODY | {"text": ""}).status_code in (400, 422)
    assert [failed for _, failed in observability._llm_calls] in ([False], [False, False])
    assert observability.llm_state(lambda: ["fake"]) == "ok"


def test_interpret_event_does_not_break_response_when_logging_fails(monkeypatch, client, llm_provider):
    monkeypatch.setattr(observability._event_logger, "info", lambda *_a, **_k: (_ for _ in ()).throw(OSError("x")))
    assert client.post("/v1/interpret", json=BODY).status_code == 200


def test_deterministic_interpret_writes_no_llm_event(client, events, llm_provider):
    response = client.post("/v1/interpret", json={"text": RA_TEXT, "data": RA_DATA})
    assert response.status_code == 200 and events.records("interpret") == []


# ==============================================================================
# 3. qit-healthcheck.sh: LLM uyarısı
# ==============================================================================

LLM_READY = ('{"status":"ready","saturated":false,"checks":{"solver_config":true,"solver_spawn":true,'
             '"memory":true,"disk":true},"llm":"%s"}')


def _set_llm(health, inst, llm):
    (health.fake / f"ready_{inst}").write_text("200\n" + LLM_READY % llm, encoding="utf-8")


def test_healthcheck_llm_degraded_is_a_warning_only_and_recovers(health):
    _set_llm(health, "a", "degraded")
    assert _keys(health.run()[1]) == [("warning", "llm.a")]
    assert health.run()[1] == []  # yinelenmez
    _set_llm(health, "a", "ok")
    assert _keys(health.run()[1]) == [("info", "llm.a")]


def test_healthcheck_llm_disabled_or_missing_field_raises_nothing(health):
    _set_llm(health, "a", "disabled")
    assert health.run()[1] == []  # eski sürümün gövdesinde llm yoksa da (b) alarm yok


def test_healthcheck_llm_degraded_does_not_count_against_serving_instances(health):
    _set_llm(health, "a", "degraded")
    _set_llm(health, "b", "degraded")
    result, alerts = health.run()
    assert _keys(alerts) == [("warning", "llm.a"), ("warning", "llm.b")]
    assert "hazır: 2/2" in result.stdout


# ==============================================================================
# 4. qit-healthcheck.sh: küme (HA) alarmları
# ==============================================================================

def test_healthcheck_one_instance_down_warns_after_partial_minutes_not_immediately(health):
    health.set_http("a", health=None)
    assert health.run(QIT_HC_HEALTH_FAILS="5")[1] == []
    _, alerts = health.run(QIT_HC_HEALTH_FAILS="5")
    assert _keys(alerts) == [("warning", "ha.partial")]
    assert "1/2" in alerts[0][2] and "hizmet sürüyor" in alerts[0][2]
    assert health.run(QIT_HC_HEALTH_FAILS="5")[1] == []  # yinelenmez


def test_healthcheck_rolling_restart_shorter_than_threshold_raises_no_ha_alarm(health):
    health.set_http("a", health=None)
    assert health.run(QIT_HC_HEALTH_FAILS="5")[1] == []  # a yeniden başlıyor (1 dakika)
    health.set_http("a")
    assert health.run(QIT_HC_HEALTH_FAILS="5")[1] == []
    health.set_http("b", health=None)  # sonra b
    assert health.run(QIT_HC_HEALTH_FAILS="5")[1] == []


def test_healthcheck_not_ready_instance_counts_as_not_serving(health):
    health.set_http("b", ready=503, status="not_ready")
    assert _keys(health.run(QIT_HC_HA_PARTIAL_MINUTES="1")[1]) == [("critical", "ready.b"), ("warning", "ha.partial")]


def test_healthcheck_degraded_instance_still_counts_as_serving(health):
    health.set_http("b", status="degraded")
    assert _keys(health.run(QIT_HC_HA_PARTIAL_MINUTES="1")[1]) == [("warning", "degraded.b")]


def test_healthcheck_no_instance_serving_is_an_immediate_critical_outage(health):
    health.set_http("a", health=None)
    health.set_http("b", ready=503, status="not_ready")
    _, alerts = health.run(QIT_HC_HEALTH_FAILS="9")
    assert ("critical", "ha.down") in _keys(alerts) and ("critical", "ready.b") in _keys(alerts)
    assert "0/2" in dict((k, m) for _, k, m in alerts)["ha.down"]
    health.set_http("a")  # a döndü: kesinti biter, yedeklilik kaybı (b) sürer
    health.fake_file("nothing", 1)
    _, alerts = health.run(QIT_HC_HEALTH_FAILS="9")
    assert ("info", "ha.down") in _keys(alerts)


def test_healthcheck_partial_alarm_recovers_with_one_info(health):
    health.set_http("a", health=None)
    health.run(QIT_HC_HEALTH_FAILS="9")
    health.run(QIT_HC_HEALTH_FAILS="9")
    health.set_http("a")
    assert _keys(health.run(QIT_HC_HEALTH_FAILS="9")[1]) == [("info", "ha.partial")]


def test_healthcheck_ha_threshold_must_be_numeric(health):
    assert health.run(QIT_HC_HA_PARTIAL_MINUTES="x")[0].returncode == 2
    assert health.run(QIT_HC_DEADLINE="1;id")[0].returncode == 2


# ==============================================================================
# 5. Süre bütçesi: askıdaki alarm kanalı 50 sn sınırını aşamaz (PR #402 açık riski)
# ==============================================================================

SLOW_RECORDER = """#!/bin/sh
# Kanal tanımlıysa (QIT_ALERT_COMMAND dolu) askıda kalır; yoksa yalnız kaydeder.
printf '%s|%s|%s|channel=%s|timeout=%s\\n' "$1" "$2" "$3" "${QIT_ALERT_COMMAND:+yes}" "${QIT_ALERT_TIMEOUT:-}" >> "$FAKE_DIR/alerts_full"
printf '%s|%s|%s\\n' "$1" "$2" "$3" >> "$FAKE_DIR/alerts"
[ -n "$QIT_ALERT_COMMAND" ] && sleep 2
exit 0
"""


def test_healthcheck_hung_alert_channel_is_cut_off_by_deadline_and_state_is_still_written(health, tmp_path):
    slow = _write_exec(tmp_path / "slow_recorder.sh", SLOW_RECORDER)
    health.fake_file("active_a", "failed")
    health.fake_file("active_b", "failed")
    health.fake_file("nginx_down", 1)
    started = time.monotonic()
    result, alerts = health.run(QIT_ALERT_SCRIPT=str(slow), QIT_ALERT_COMMAND="/bin/true", QIT_HC_DEADLINE="5")
    elapsed = time.monotonic() - started
    keys = _keys(alerts)
    # Tüm alarmlar iletildi (kanalsız olanlar journal'a), hiçbiri kaybolmadı.
    assert ("critical", "unit.a") in keys and ("critical", "unit.b") in keys and ("critical", "nginx") in keys
    full = (health.fake / "alerts_full").read_text(encoding="utf-8").splitlines()
    with_channel = [line for line in full if "|channel=yes|" in line]
    journal_only = [line for line in full if "|channel=|" in line]
    assert with_channel and journal_only  # süre bitince kalan alarmlar yalnız journal'a gitti
    # Kanal zaman aşımı kalan süreyi aşmadı.
    assert all(1 <= int(line.rsplit("timeout=", 1)[1]) <= 5 for line in with_channel)
    assert result.returncode == 1 and "kanal teslimi atlanan: " in result.stdout
    assert "kanal teslimi atlanan: 0" not in result.stdout
    assert (health.state / "state").read_text(encoding="utf-8").count("alarm.unit.a=1") == 1  # durum yazıldı
    assert elapsed < 15


def test_healthcheck_deadline_does_not_skip_channels_while_time_remains(health, tmp_path):
    slow = _write_exec(tmp_path / "slow_recorder.sh", SLOW_RECORDER)
    health.fake_file("active_a", "failed")
    result, alerts = health.run(QIT_ALERT_SCRIPT=str(slow), QIT_ALERT_COMMAND="/bin/true", QIT_HC_DEADLINE="40")
    assert ("critical", "unit.a") in _keys(alerts)
    assert result.returncode == 0 and "kanal teslimi atlanan: 0" in result.stdout


def test_alert_channels_share_one_total_timeout(fake_bin, tmp_path):
    marker = tmp_path / "curl.called"
    _write_exec(fake_bin / "curl", f"#!/bin/sh\ntouch {marker}\n")
    hung = _write_exec(fake_bin / "hung", "#!/bin/sh\ncat >/dev/null\nsleep 30\n")
    env = _base_env(fake_bin) | {"QIT_ALERT_COMMAND": str(hung), "QIT_ALERT_TIMEOUT": "2",
                                 "QIT_ALERT_WEBHOOK_URL": "https://hook.example.internal/x"}
    started = time.monotonic()
    result = _run([str(ALERT), "critical", "k", "m"], env)
    assert result.returncode == 1
    assert time.monotonic() - started < 6  # kanal başına değil, toplam 2 sn bütçe
    assert not marker.exists() and "zaman bütçesi" in result.stderr
    assert "<2>QIT ALARM [critical]" in result.stdout  # journal yine yazıldı


def test_alert_webhook_gets_only_the_remaining_budget(fake_bin, tmp_path):
    _write_exec(fake_bin / "curl", f'#!/bin/sh\necho "$@" > {tmp_path}/curl.args\ncat >/dev/null\n')
    env = _base_env(fake_bin) | {"QIT_ALERT_TIMEOUT": "7", "QIT_ALERT_WEBHOOK_URL": "https://hook.example.internal/x"}
    assert _run([str(ALERT), "info", "k", "m"], env).returncode == 0
    max_time = (tmp_path / "curl.args").read_text(encoding="utf-8").split("--max-time ")[1].split()[0]
    assert 1 <= int(max_time) <= 7


# ==============================================================================
# 6. Kılavuz ve örnek yapılandırma
# ==============================================================================

def test_guide_and_examples_document_ha_llm_and_alert_budget():
    from pathlib import Path
    pilot = Path(__file__).resolve().parents[1] / "deploy/pilot"
    guide = (pilot / "PILOT_OPERATIONS_GUIDE.md").read_text(encoding="utf-8")
    for needle in ("ha.down", "ha.partial", "QIT_HC_HA_PARTIAL_MINUTES", "QIT_HC_DEADLINE", '"event":"interpret"',
                   "`status` ve `checks`'i **etkilemez**", "pasif", "toplamdır"):
        assert needle in guide, needle
    env = (pilot / "healthcheck.env.example").read_text(encoding="utf-8")
    assert "QIT_HC_HA_PARTIAL_MINUTES=2" in env and "QIT_HC_DEADLINE=40" in env
    # Süre bütçesi birimin zaman aşımının altında kalmalı.
    unit = (pilot / "qit-healthcheck.service").read_text(encoding="utf-8")
    assert "TimeoutStartSec=50s" in unit
