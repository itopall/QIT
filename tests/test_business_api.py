"""HTTP contract for deterministic business facts and canonical decision reuse."""
from fastapi.testclient import TestClient

from qit_solver.api import app


def _facts():
    return {'currency': 'TL',
            'employees': [{'name': 'Ahmet', 'capacity': 1, 'hourly_cost': 300, 'skills': ['Montaj']}],
            'tasks': [{'name': 'Montaj', 'duration_hours': 2, 'required_skill': 'Montaj'}]}


def test_business_model_http_and_existing_decision_stack():
    with TestClient(app, base_url='http://127.0.0.1', raise_server_exceptions=False) as client:
        modeled = client.post('/v1/business/workforce/model', json={'problem': _facts()})
        assert modeled.status_code == 200
        data = modeled.json()
        assert data['status'] == 'READY'
        assert data['canonical_problem']['task_eligibility'] == {'Montaj': ['Ahmet']}
        assert data['provenance'][0]['derived_cost'] == 600
        solved = client.post('/v1/decision/solve', json={'problem': data['canonical_problem'], 'solver': 'auto'})
        assert solved.status_code == 200
        assert solved.json()['analysis']['validation_status'] == 'VALID'
        assert solved.json()['analysis']['objective_value'] == 600
        bad = _facts()
        bad['tasks'][0]['required_skill'] = 'Kaynak'
        missing = client.post('/v1/business/workforce/model', json={'problem': bad})
        assert missing.status_code == 422
        assert missing.json()['error']['code'] == 'MISSING_SKILL'
        assert 'Kaynak' in missing.json()['error']['message']
        assert missing.json()['error']['details']['recovery']
