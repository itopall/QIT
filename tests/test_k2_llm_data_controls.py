"""K2 (#366) tasarım 8 / kabul ölçütü 9: LLM veri çıkışı denetimleri (SK-14).

- Sunucu izin listesi (`QIT_LLM_PROVIDER`): listede olmayan sağlayıcı 422; anahtar tanımlı ama izin
  kapalıyken dış çağrı (Anthropic istemcisi kurulumu dahil) yok.
- Sağlayıcıya varsayılan olarak yalnız metin gider; yapılandırılmış `data` yalnız `llm_data_consent: true`
  ile ve yalnız tanınan alanlarıyla gider.
- Sağlayıcı isteğinde kullanıcı adı, çerez veya oturum kimliği yok.
- Sağlayıcı hatasında anahtar veya ham yanıt gövdeye ve günlüğe düşmez.
- Web arayüzü: kalıcı uyarı, `data` için her istekte onay kutusu.

Gerçek Anthropic çağrısı yoktur; sağlayıcı ve istemci sahte nesnedir.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.llm_interpreter import (LLMProblemInterpreter, InterpretationFailure, PROVIDERS,
                                        configured_llm_providers)
from qit_solver.providers.anthropic_provider import AnthropicProblemProposalProvider
from qit_solver.providers.policy import data_for_provider, llm_provider_allowlist, provider_allowed

WEB = Path(__file__).resolve().parents[1] / "qit_solver" / "web"
SECRET_KEY = "sk-test-SECRET-key-0123456789"
RAW_BODY = "RAW-PROVIDER-BODY-DO-NOT-LEAK"
TEXT = "Assign T1, T2 and T3 to R1 and R2 while minimizing total assignment cost."
DATA = {"tasks": ["T1", "T2", "T3"], "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {"T1": {"R1": 1, "R2": 2}, "T2": {"R1": 2, "R2": 1}, "T3": {"R1": 1, "R2": 2}},
        "drop_enabled": False, "metadata": {"owner_note": "serbest içerik"}}
SOCK = "/run/qit/qit.sock"


def proposal():
    return {"proposed_family": "constrained_resource_allocation", "proposed_objective": "total_cost",
            "extracted_fields": {}, "missing_information": [], "ambiguities": [],
            "unsupported_requirements": [], "evidence": []}


def sdk_reply():
    """Sahte Anthropic SDK yanıtı: Claude kablo biçiminde (liste) boş öneri."""
    wire = {**proposal(), "extracted_fields": [], "evidence": []}
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(wire))])


class Recorder:
    def __init__(self, output=None, error=None):
        self.calls, self.output, self.error = [], output if output is not None else proposal(), error

    def generate_problem_proposal(self, text, data):
        self.calls.append((text, data))
        if self.error:
            raise self.error
        return self.output


class _UnixSocketScope:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = dict(scope, server=(SOCK, None), client=None)
        await self.app(scope, receive, send)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("QIT_LLM_PROVIDER", "ANTHROPIC_API_KEY", "QIT_ANTHROPIC_USE_PROFILE", "QIT_IDENTITY_MODE"):
        monkeypatch.delenv(name, raising=False)
    saved = dict(PROVIDERS)
    PROVIDERS.clear()
    yield
    PROVIDERS.clear()
    PROVIDERS.update(saved)


def register(rec: Recorder, name: str = "rec") -> Recorder:
    PROVIDERS[name] = rec
    return rec


def client(**kwargs):
    return TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False, **kwargs)


def body(**extra):
    return {"text": TEXT, "data": DATA, "interpreter": "llm", "provider": "rec", **extra}


def code(response):
    return response.json()["error"]["code"]


# ------------------------------------------------------------------ izin listesi

def test_allowlist_default_closed_and_parsing(monkeypatch):
    assert llm_provider_allowlist() == frozenset() and not provider_allowed("anthropic")
    monkeypatch.setenv("QIT_LLM_PROVIDER", " anthropic , ,Bad Name,deterministic, rec_2 ,x")
    assert llm_provider_allowlist() == frozenset({"anthropic", "rec_2", "x"})
    assert not provider_allowed("deterministic") and not provider_allowed(5) and not provider_allowed(None)


def test_registered_provider_not_on_allowlist_gets_422_and_no_call(monkeypatch):
    rec = register(Recorder())
    with client() as c:
        assert c.get("/v1/capabilities").json()["configured_llm_providers"] == []
        r = c.post("/v1/interpret", json=body())
        assert r.status_code == 422 and code(r) == "INTERPRETER_UNAVAILABLE"
        monkeypatch.setenv("QIT_LLM_PROVIDER", "other")
        r = c.post("/v1/interpret", json=body())
        assert r.status_code == 422 and code(r) == "INTERPRETER_UNAVAILABLE"
        assert c.get("/v1/capabilities").json()["configured_llm_providers"] == []
        monkeypatch.setenv("QIT_LLM_PROVIDER", "rec")
        assert c.post("/v1/interpret", json=body()).status_code == 200
        assert c.get("/v1/capabilities").json()["configured_llm_providers"] == ["rec"]
    assert len(rec.calls) == 1
    monkeypatch.delenv("QIT_LLM_PROVIDER")
    with pytest.raises(InterpretationFailure):
        LLMProblemInterpreter("rec")


def test_api_key_without_allowlist_makes_no_external_call(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET_KEY)
    with patch("anthropic.Anthropic") as sdk, client() as c:
        assert configured_llm_providers() == []
        r = c.post("/v1/interpret", json=body(provider="anthropic"))
        assert r.status_code == 422 and code(r) == "INTERPRETER_UNAVAILABLE"
        assert c.get("/v1/capabilities").json()["configured_llm_providers"] == []
        sdk.assert_not_called()
        assert "anthropic" not in PROVIDERS
        # Deterministik yol anahtardan etkilenmez.
        assert c.post("/v1/interpret", json={"text": TEXT, "data": DATA}).status_code == 200
        sdk.assert_not_called()


def test_anthropic_registers_only_with_allowlist_and_key(monkeypatch):
    with patch("anthropic.Anthropic") as sdk:
        monkeypatch.setenv("QIT_LLM_PROVIDER", "anthropic")
        assert configured_llm_providers() == []             # izin var, anahtar yok
        monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET_KEY)
        assert configured_llm_providers() == ["anthropic"]  # ikisi de var
        sdk.assert_called_once()
        monkeypatch.delenv("QIT_LLM_PROVIDER")
        assert configured_llm_providers() == [] and "anthropic" not in PROVIDERS  # izin geri alındı


# ------------------------------------------------------------------ veri onayı ve en az veri

def test_provider_gets_text_only_by_default_and_data_only_with_consent(monkeypatch):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "rec")
    rec = register(Recorder())
    with client() as c:
        for extra in ({}, {"llm_data_consent": False}):
            r = c.post("/v1/interpret", json=body(**extra))
            assert r.status_code == 200 and r.json()["data_sent_to_provider"] is False
            assert r.json()["draft"]["status"] == "DRAFT_READY"  # veri yerelde yine doğrulamada kullanılır
        assert [call[1] for call in rec.calls] == [{}, {}]
        r = c.post("/v1/interpret", json=body(llm_data_consent=True))
        assert r.status_code == 200 and r.json()["data_sent_to_provider"] is True
    text, sent = rec.calls[-1]
    assert text == TEXT
    assert "metadata" not in sent and set(sent) == set(DATA) - {"metadata"}


def test_consent_without_data_sends_nothing_and_unknown_keys_are_dropped():
    assert data_for_provider(None, consent=True) == {}
    assert data_for_provider({"tasks": ["T1"]}, consent=False) == {}
    assert data_for_provider({"tasks": ["T1"], "secret_blob": "x", "metadata": {"a": 1}}, consent=True) == {
        "tasks": ["T1"]}


@pytest.mark.parametrize("bad", ["true", 1, None, [], {}])
def test_consent_must_be_boolean(monkeypatch, bad):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "rec")
    rec = register(Recorder())
    with client() as c:
        r = c.post("/v1/interpret", json=body(llm_data_consent=bad))
    assert r.status_code == 400 and code(r) == "INVALID_REQUEST" and not rec.calls


def test_consent_rejected_for_deterministic_interpreter():
    with client() as c:
        r = c.post("/v1/interpret", json={"text": TEXT, "data": DATA, "llm_data_consent": True})
    assert r.status_code == 400 and code(r) == "INVALID_REQUEST"


# ------------------------------------------------------------------ istekte kimlik yok

def test_provider_request_carries_no_user_cookie_or_session(monkeypatch):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "rec,anthropic")
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET_KEY)
    sdk_client = Mock()
    sdk_client.beta.messages.create.return_value = sdk_reply()
    rec = register(Recorder())
    cookie = "qit_production_v2=SESSIONTOKEN-123"
    headers = {"X-QIT-User": "alice.smith", "Cookie": cookie, "X-QIT-Tab-ID": "TAB-777"}
    with patch("anthropic.Anthropic", return_value=sdk_client), \
            TestClient(_UnixSocketScope(api.app), base_url="http://localhost", headers=headers) as c:
        assert c.post("/v1/interpret", json=body(llm_data_consent=True)).status_code == 200
        assert c.post("/v1/interpret", json=body(provider="anthropic", llm_data_consent=True)).status_code == 200
    blob = repr(rec.calls) + repr(sdk_client.beta.messages.create.call_args_list)
    for needle in ("alice", "SESSIONTOKEN", "TAB-777", "qit_production_v2", "X-QIT-User"):
        assert needle not in blob
    kwargs = sdk_client.beta.messages.create.call_args.kwargs
    assert set(kwargs) == {"model", "max_tokens", "system", "messages", "output_config", "betas", "fallbacks"}
    assert "tools" not in kwargs and len(kwargs["messages"]) == 1  # araç yok, sohbet durumu yok


# ------------------------------------------------------------------ hata gövdesi ve günlük

def test_provider_failure_leaks_neither_key_nor_raw_body(monkeypatch, caplog):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "rec")
    rec = register(Recorder(error=RuntimeError(f"401 key={SECRET_KEY} body={RAW_BODY}")))
    caplog.set_level(logging.DEBUG)
    with client() as c:
        r = c.post("/v1/interpret", json=body())
        assert r.status_code == 502 and code(r) == "PROVIDER_FAILURE"
        rec.error, rec.output = None, RAW_BODY + SECRET_KEY
        r2 = c.post("/v1/interpret", json=body())
    assert r2.status_code == 422 and code(r2) == "INVALID_PROVIDER_OUTPUT"
    for text in (r.text, r2.text, caplog.text):
        assert SECRET_KEY not in text and RAW_BODY not in text


def test_anthropic_adapter_failure_is_sanitized_end_to_end(monkeypatch, caplog):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET_KEY)
    sdk_client = Mock()
    sdk_client.beta.messages.create.side_effect = RuntimeError(f"Incorrect API key {SECRET_KEY}: {RAW_BODY}")
    caplog.set_level(logging.DEBUG)
    with patch("anthropic.Anthropic", return_value=sdk_client), client() as c:
        r = c.post("/v1/interpret", json=body(provider="anthropic"))
    assert r.status_code == 502 and code(r) == "PROVIDER_FAILURE"
    assert SECRET_KEY not in r.text + caplog.text and RAW_BODY not in r.text + caplog.text
    with pytest.raises(Exception) as direct:
        AnthropicProblemProposalProvider(client=sdk_client).generate_problem_proposal("t", {})
    assert SECRET_KEY not in str(direct.value) and RAW_BODY not in str(direct.value)
    assert direct.value.__cause__ is None


# ------------------------------------------------------------------ web arayüzü

def test_web_ui_warning_and_per_request_consent():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'id="llm-block"' in html and 'id="llm-block" class="llm-block" role="group" aria-labelledby="llm-title" hidden' in html
    assert "üçüncü taraf" in html and "dış bir yapay zekâ sağlayıcısına" in html
    consent = html[html.index('id="llm-data-consent"') - 20:html.index('id="llm-data-consent"') + 120]
    assert "checked" not in consent and "disabled" in consent  # varsayılan: onaysız
    assert html.index('id="llm-warning"') < html.index('id="interpret-llm"')  # uyarı düğmeden önce, hep görünür
    assert "aria-describedby=\"llm-warning\"" in html
    # Sağlayıcı seçenekleri yalnız sunucu yetenek listesinden gelir; onay her istekte sıfırlanır.
    assert "configured_llm_providers" in js and "llm_data_consent" in js
    assert "$('llm-data-consent').checked=false" in js
    assert "user" not in js[js.index("async function interpret"):js.index("function syncLlmConsent")].lower().replace("kullanıcı", "")
