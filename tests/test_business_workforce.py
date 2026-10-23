"""Focused deterministic workforce modeling and existing-stack integration."""
from copy import deepcopy
import asyncio
import json

import pytest
from starlette.requests import Request

import qit_solver.api as api
from qit_solver.business.workforce import WorkforceInputError, build_workforce_model, normalize_label
from qit_solver.decision import compare_solvers, scenario, solve_and_analyze
from qit_solver.model import parse_problem_dict


@pytest.fixture
def facts():
    return {
        'currency': 'TL',
        'employees': [
            {'name': 'Ahmet', 'capacity': 2, 'hourly_cost': 300, 'skills': ['Montaj', 'Paketleme']},
            {'name': 'Mehmet', 'capacity': 2, 'hourly_cost': 250, 'skills': ['Sevkiyat', 'Paketleme']},
            {'name': 'Ayşe', 'capacity': 2, 'hourly_cost': 350, 'skills': ['Kalite Kontrol', 'Paketleme']},
        ],
        'tasks': [
            {'name': 'Montaj', 'duration_hours': 2, 'required_skill': 'Montaj'},
            {'name': 'Paketleme', 'duration_hours': 1, 'required_skill': 'Paketleme'},
            {'name': 'Kalite Kontrol', 'duration_hours': 1.5, 'required_skill': 'Kalite Kontrol'},
            {'name': 'Sevkiyat', 'duration_hours': 1, 'required_skill': 'Sevkiyat'},
        ],
    }


def test_normalization_eligibility_cost_provenance_and_canonical_validation(facts):
    assert normalize_label('  MONTAJ\t') == normalize_label('Montaj')
    facts['tasks'][0]['required_skill'] = '  mOnTaJ  '
    result = build_workforce_model(facts)
    p = parse_problem_dict(result['canonical_problem'])
    assert result['status'] == 'READY' and result['currency'] == 'TL'
    assert p.resources == ['Ahmet', 'Mehmet', 'Ayşe']
    assert p.tasks == ['Montaj', 'Paketleme', 'Kalite Kontrol', 'Sevkiyat']
    assert p.task_eligibility['Montaj'] == ['Ahmet']
    assert p.cost_matrix['Montaj'] == {'Ahmet': 600}
    assert p.cost_matrix['Kalite Kontrol'] == {'Ayşe': 525}
    eligible = next(x for x in result['provenance'] if x['task'] == 'Montaj' and x['employee'] == 'Ahmet')
    assert eligible['hourly_cost'] == 300 and eligible['duration_hours'] == 2
    assert eligible['derived_cost'] == 600 and eligible['formula'] == 'hourly_cost × duration_hours'
    assert eligible['hourly_cost_decimal'] == '300'
    assert eligible['duration_hours_decimal'] == '2'
    assert eligible['derived_cost_decimal'] == '600'
    ineligible = next(x for x in result['provenance'] if x['task'] == 'Montaj' and x['employee'] == 'Mehmet')
    assert not ineligible['eligible'] and ineligible['derived_cost'] is None
    assert 'Mehmet' not in p.cost_matrix['Montaj']
    assert 'TL' not in str(p.to_dict()) and 'provenance' not in p.to_dict()
    assert 'yalnızca girilen' in result['limitation']


def test_existing_exact_heuristic_comparison_and_scenario(facts):
    p = parse_problem_dict(build_workforce_model(facts)['canonical_problem'])
    exact = solve_and_analyze(p, 'exact_reference')['analysis']
    heuristic = solve_and_analyze(p, 'classical_heuristic')['analysis']
    assert exact['validation_status'] == heuristic['validation_status'] == 'VALID'
    assert exact['objective_value'] == 1625
    assert exact['optimality_status'] == 'PROVEN_MODEL_OPTIMUM'
    assert all(x['resource'] in p.task_eligibility[x['task']] for x in exact['metrics']['assignments'])
    comparison = compare_solvers(p)
    assert {x['solver'] for x in comparison['rows']} == {'exact_reference', 'classical_heuristic'}
    assert all(x['valid'] for x in comparison['rows'])
    changed = scenario(p, {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1})
    assert changed['impact']['feasible']
    assert changed['impact']['objective_before'] == 1625
    assert changed['impact']['objective_after'] == 1675
    assert changed['impact']['delta'] == 50
    assert changed['impact']['changed_decisions'] == [{'item': 'Paketleme', 'before': 'Mehmet', 'after': 'Ahmet'}]


@pytest.mark.parametrize('edit,code', [
    (lambda f: f['employees'][0].update(capacity=1.5), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['employees'][0].update(hourly_cost=-1), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['employees'][0].update(hourly_cost=float('nan')), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['employees'][0].update(hourly_cost=float('inf')), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['tasks'][0].update(duration_hours=0), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['employees'][1].update(name=' ahmet '), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['employees'][0].update(skills=['Montaj', ' montaj ']), 'INVALID_BUSINESS_DATA'),
    (lambda f: f['tasks'][0].update(required_skill='Kaynak'), 'MISSING_SKILL'),
    (lambda f: [e.update(capacity=0) for e in f['employees']], 'CAPACITY_INFEASIBLE'),
    (lambda f: f['employees'][1].update(capacity=0), 'CAPACITY_INFEASIBLE'),
])
def test_invalid_facts_rejected_in_turkish(facts, edit, code):
    data = deepcopy(facts)
    edit(data)
    with pytest.raises(WorkforceInputError) as error:
        build_workforce_model(data)
    assert error.value.code == code
    assert error.value.recovery or code == 'INVALID_BUSINESS_DATA'
    assert 'Impossible problem' not in str(error.value)


def test_currency_is_presentation_metadata(facts):
    tl = build_workforce_model(facts)
    facts['currency'] = 'USD'
    usd = build_workforce_model(facts)
    assert usd['currency'] == 'USD'
    assert usd['canonical_problem'] == tl['canonical_problem']


def test_business_api_boundary_without_socket(facts, monkeypatch):
    async def direct(function, *args):
        return function(*args)

    async def receive():
        return {'type': 'http.request', 'body': json.dumps({'problem': facts}).encode(), 'more_body': False}

    monkeypatch.setattr(api, 'run_in_threadpool', direct)
    request = Request({'type': 'http', 'method': 'POST', 'headers': [(b'content-type', b'application/json')]}, receive)
    response = asyncio.run(api.workforce_business_model(request))
    assert response.status_code == 200
    assert json.loads(response.body)['canonical_problem']['cost_matrix']['Montaj']['Ahmet'] == 600
