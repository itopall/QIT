"""QIT-SEC-01: Host/Origin/Content-Type/body-size boundary for every /v1 route, incl. direct Uvicorn."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from qit_solver import api, llm_interpreter

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / 'examples/resource_allocation_sample.json').read_text())
JSON = {'Content-Type': 'application/json'}
EVIL = 'http://evil.example'


class Recorder:
    """Stands in for the solver worker and an LLM provider; never touches the network."""

    def __init__(self):
        self.solves, self.proposals = [], []

    async def execute(self, kind, problem, **kwargs):
        self.solves.append(kind)
        raise api.ExecutionFailure('busy')

    def generate_problem_proposal(self, text, data):
        self.proposals.append(text)
        return {}


@pytest.fixture
def calls(monkeypatch):
    monkeypatch.setenv('QIT_LLM_PROVIDER', 'sec01')  # #366: sunucu izin listesi
    recorder = Recorder()
    monkeypatch.setattr(api, 'execute', recorder.execute)
    monkeypatch.setitem(llm_interpreter.PROVIDERS, 'sec01', recorder)
    return recorder


@pytest.fixture
def client():
    return TestClient(api.app, base_url='http://127.0.0.1')


ROUTES = [('/v1/solve', {'problem': RA, 'solver': 'exact_reference'}),
          ('/v1/interpret', {'text': 'görevleri ata', 'interpreter': 'llm', 'provider': 'sec01'}),
          ('/v1/solve-draft', {'draft': {}, 'approval': True})]


def code(response):
    return response.status_code, response.json()['error']['code']


@pytest.mark.parametrize('path,body', ROUTES)
def test_malicious_requests_never_reach_solver_or_provider(client, calls, path, body):
    raw = json.dumps(body)
    assert code(client.post(path, content=raw, headers={**JSON, 'Origin': EVIL})) == (400, 'INVALID_REQUEST')
    assert code(client.post(path, content=raw, headers={**JSON, 'Origin': 'null'})) == (400, 'INVALID_REQUEST')
    assert code(client.post(path, content=raw, headers={**JSON, 'Host': 'attacker.example:8000',
                                                         'Origin': 'http://attacker.example:8000'})) == (400, 'INVALID_REQUEST')
    assert code(client.post(path, content=raw, headers={'Content-Type': 'text/plain'})) == (415, 'UNSUPPORTED_MEDIA_TYPE')
    assert code(client.post(path, content=raw)) == (415, 'UNSUPPORTED_MEDIA_TYPE')
    big = raw[:-1] + ', "pad": "' + 'A' * api.JSON_BODY_LIMIT + '"}'
    assert code(client.post(path, content=big, headers=JSON)) == (413, 'REQUEST_TOO_LARGE')
    chunks = (part.encode() for part in (big[:1000], big[1000:]))  # no Content-Length: limit enforced while reading
    assert code(client.post(path, content=chunks, headers=JSON)) == (413, 'REQUEST_TOO_LARGE')
    assert calls.solves == [] and calls.proposals == []


@pytest.mark.parametrize('host', ['127.0.0.1:8000', 'localhost:8000', 'LOCALHOST', '[::1]:8000', '[::1]'])
def test_loopback_hosts_with_matching_origin_reach_the_service(client, calls, host):
    headers = {**JSON, 'Host': host, 'Origin': f'http://{host.lower()}'}
    assert code(client.post('/v1/solve', json={'problem': RA}, headers=headers)) == (503, 'solver_busy')
    assert client.post('/v1/interpret', json={'text': 'x', 'interpreter': 'llm', 'provider': 'sec01'},
                       headers=headers).status_code == 422
    assert calls.solves == ['solve'] and calls.proposals == ['x']


@pytest.mark.parametrize('host', ['attacker.example', 'localhost.attacker.example', '127.0.0.1.nip.io:8000',
                                  '::1', '[::1', '[::1]x', 'localhost:80a', '', '0.0.0.0:8000', '192.168.1.5:8000', 'testserver'])
def test_foreign_or_malformed_host_is_rejected_on_all_v1_routes(client, calls, host):
    assert code(client.get('/v1/capabilities', headers={'Host': host})) == (400, 'INVALID_REQUEST')
    assert code(client.post('/v1/solve', json={'problem': RA}, headers={'Host': host})) == (400, 'INVALID_REQUEST')
    assert calls.solves == []


def test_root_path_prefix_does_not_bypass_the_boundary(calls):
    prefixed = TestClient(api.app, base_url='http://127.0.0.1', root_path='/prefix')
    assert code(prefixed.get('/prefix/v1/capabilities', headers={'Host': 'attacker.example'})) == (400, 'INVALID_REQUEST')
    assert code(prefixed.post('/prefix/v1/solve', json={'problem': RA}, headers={'Origin': EVIL})) == (400, 'INVALID_REQUEST')
    assert prefixed.get('/prefix/v1/capabilities').status_code == 200 and calls.solves == []


def test_v2_routes_accept_ipv6_loopback_and_keep_their_own_checks(client):
    response = client.post('/v1/business/production/editor/start', json={}, headers={'Host': '[::1]:8000'})
    assert response.json()['error']['message'] == 'Geçerli sekme kimliği gerekli.'  # past the host check
    response = client.post('/v1/business/production/editor/start', json={}, headers={'Origin': EVIL})
    assert response.json()['error']['message'] == 'Origin uyuşmuyor.'


def test_requests_without_origin_and_non_v1_pages_still_work(client):
    assert client.post('/v1/solve', json={'problem': RA, 'solver': 'exact_reference'}).json()['objective_value'] == 14
    assert client.get('/', headers={'Host': 'attacker.example'}).status_code == 200
    assert client.get('/health').json()['status'] == 'ok'


def test_direct_uvicorn_enforces_the_boundary():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != 'ANTHROPIC_API_KEY'}
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'qit_solver.api:app', '--host', '127.0.0.1',
                                '--port', str(port)], cwd=ROOT, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(100):
            try:
                httpx.get(base + '/health', timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail('uvicorn did not start')
        body = {'problem': RA, 'solver': 'exact_reference'}
        with httpx.Client(base_url=base, timeout=30) as http:
            assert http.post('/v1/solve', json=body, headers={'Host': 'attacker.example'}).status_code == 400
            assert http.post('/v1/solve', json=body, headers={'Origin': EVIL}).status_code == 400
            assert http.post('/v1/solve', content=json.dumps(body), headers={'Content-Type': 'text/plain'}).status_code == 415
            big = json.dumps(body)[:-1] + ', "pad": "' + 'A' * api.JSON_BODY_LIMIT + '"}'
            assert http.post('/v1/solve', content=big, headers=JSON).status_code == 413
            ok = http.post('/v1/solve', json=body, headers={'Origin': base})
            assert ok.status_code == 200 and ok.json()['objective_value'] == 14
    finally:
        process.terminate()
        process.wait(timeout=10)
