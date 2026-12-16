"""Socket-free checks for the UI/API/canonical scenario contract."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess

import pytest
from starlette.requests import Request

import qit_solver.api as api
import qit_solver.decision as decision
from qit_solver.business.workforce import build_workforce_model
from qit_solver.exceptions import SolutionValidationError
from qit_solver.model import parse_problem_dict

JS = Path(__file__).resolve().parents[1] / 'qit_solver' / 'web' / 'scenario_contract.js'


@pytest.fixture
def workforce_problem():
    facts = {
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
    return parse_problem_dict(build_workforce_model(facts)['canonical_problem'])


def _node(payload):
    source = """
const fs=require('fs');
const contract=require(process.argv[1]);
const data=JSON.parse(fs.readFileSync(0,'utf8'));
const operation=contract.operation(data.family,data.target,data.capacity);
let verdict='OK';
try { contract.verify(data.packet,data.baseline,operation); }
catch(error) { verdict=error.message; }
process.stdout.write(JSON.stringify({operation,verdict}));
"""
    result = subprocess.run(['node', '-e', source, str(JS)], input=json.dumps(payload), text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def test_business_scenario_api_mutation_validation_and_baseline(workforce_problem, monkeypatch):
    original = deepcopy(workforce_problem.to_dict())
    operation = {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1}
    modified = decision.scenario_problem(workforce_problem, operation)
    assert modified.capacities['Mehmet'] == 1
    assert modified.capacities['Ahmet'] == 2
    packet = decision.scenario(workforce_problem, operation)
    assert packet['operation'] == operation
    assert packet['baseline']['problem'] == original
    assert packet['baseline']['analysis']['objective_value'] == 1625
    assert packet['scenario_problem'] == modified.to_dict()
    assert packet['scenario']['problem'] == modified.to_dict()
    assert packet['scenario']['analysis']['validation_status'] == 'VALID'
    assert packet['scenario']['result']['validation_status'] == 'VALID'
    assert packet['impact']['objective_after'] == 1675
    assert packet['impact']['delta'] == 50
    assert packet['impact']['changed_decisions'] == [{'item': 'Paketleme', 'before': 'Mehmet', 'after': 'Ahmet'}]
    usage = {row['resource']: row for row in packet['scenario']['analysis']['metrics']['resources']}
    assert usage['Mehmet']['used'] == usage['Mehmet']['capacity'] == 1
    assert packet['scenario']['analysis']['metrics']['assignments'][1]['resource'] == 'Ahmet'
    assert workforce_problem.to_dict() == original

    async def direct(function, *args):
        return function(*args)

    async def receive():
        return {'type': 'http.request', 'body': json.dumps({'problem': original, 'operation': operation}).encode(), 'more_body': False}

    monkeypatch.setattr(api, 'run_in_threadpool', direct)
    response = asyncio.run(api.decision_scenario(Request({'type': 'http', 'method': 'POST', 'headers': [(b'content-type', b'application/json')]}, receive)))
    routed = json.loads(response.body)
    assert response.status_code == 200
    assert routed['operation'] == operation
    assert routed['scenario_problem']['capacities']['Mehmet'] == 1
    assert routed['scenario']['analysis']['metrics']['resources'][1]['used'] == 1

    checked = _node({'family': workforce_problem.problem_type, 'target': 'Mehmet', 'capacity': '1',
                     'packet': packet, 'baseline': original})
    assert checked == {'operation': operation, 'verdict': 'OK'}


def test_scenario_contract_rejects_wrong_target_stale_or_over_capacity(workforce_problem):
    operation = {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1}
    packet = decision.scenario(workforce_problem, operation)
    payload = {'family': workforce_problem.problem_type, 'target': 'Mehmet', 'capacity': '1',
               'packet': packet, 'baseline': workforce_problem.to_dict()}
    wrong = deepcopy(payload)
    wrong['packet']['operation']['resource'] = 'Ahmet'
    assert 'uyuşmuyor' in _node(wrong)['verdict']
    stale = deepcopy(payload)
    stale['packet']['scenario_problem']['capacities']['Mehmet'] = 2
    assert 'doğrulanamadı' in _node(stale)['verdict']
    invalid = deepcopy(payload)
    row = next(x for x in invalid['packet']['scenario']['analysis']['metrics']['resources'] if x['resource'] == 'Mehmet')
    row['used'] = 2
    assert 'kapasitesini aşıyor' in _node(invalid)['verdict']
    # The reported unchanged result is the exact fingerprint of reducing the
    # old default target Ahmet, whose baseline usage is already one job.
    ahmet = decision.scenario(workforce_problem, {'type': 'capacity', 'resource': 'Ahmet', 'capacity': 1})
    assert ahmet['impact']['objective_after'] == 1625
    assert ahmet['impact']['delta'] == 0
    assert ahmet['impact']['changed_decisions'] == []
    assert next(x for x in ahmet['scenario']['analysis']['metrics']['resources'] if x['resource'] == 'Mehmet')['used'] == 2
    assert _node({'family': workforce_problem.problem_type, 'target': 'Ahmet', 'capacity': '1',
                  'packet': ahmet,
                  'baseline': workforce_problem.to_dict()})['operation']['resource'] == 'Ahmet'


def test_server_rejects_badly_bound_scenario_result(workforce_problem, monkeypatch):
    actual = decision.solve_and_analyze
    def forged(problem, solver_id='auto'):
        result = actual(workforce_problem, solver_id)
        if problem.capacities['Mehmet'] == 1:
            result['problem'] = problem.to_dict()
            row = next(x for x in result['analysis']['metrics']['resources'] if x['resource'] == 'Mehmet')
            row['capacity'] = 1
        return result
    monkeypatch.setattr(decision, 'solve_and_analyze', forged)
    with pytest.raises(SolutionValidationError, match='capacity'):
        decision.scenario(workforce_problem, {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1})


def test_manual_ra_and_production_scenarios_keep_their_semantics():
    manual = parse_problem_dict({'problem_id':'manual','problem_type':'constrained_resource_allocation',
        'tasks':['T1','T2','T3'],'resources':['R1','R2'],'capacities':{'R1':2,'R2':1},
        'cost_matrix':{'T1':{'R1':1,'R2':5},'T2':{'R1':4,'R2':1},'T3':{'R1':2,'R2':3}},'drop_enabled':False})
    ra = decision.scenario(manual, {'type':'capacity','resource':'R1','capacity':1})
    assert not ra['impact']['feasible']
    assert ra['baseline']['analysis']['objective_value'] == 4
    production = parse_problem_dict({'problem_id':'production','problem_type':'parallel_machine_scheduling',
        'jobs':['A','B'],'machines':['M1','M2'],
        'processing_times':{'A':{'M1':2,'M2':3},'B':{'M1':3,'M2':2}}})
    operation = {'type':'machine_unavailable','machine':'M1'}
    scheduled = decision.scenario(production, operation)
    assert scheduled['impact']['feasible']
    assert 'M1' not in scheduled['scenario_problem']['machines']
    assert _node({'family':production.problem_type,'target':'M1','capacity':None,
                  'packet':scheduled,'baseline':production.to_dict()})['verdict'] == 'OK'


def _infeasible_reason(family, impact):
    source = """
const fs=require('fs');
const contract=require(process.argv[1]);
const data=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(contract.infeasibleReason(data.family,data.impact,()=>'PROVEN_RA_MESSAGE')));
"""
    result = subprocess.run(['node', '-e', source, str(JS)], input=json.dumps({'family': family, 'impact': impact}),
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


@pytest.mark.parametrize('family,impact,expected', [
    # #495: kaynak tahsisinde kanıtsız sezgisel başarısızlığı kapasite (kanıtlı çözümsüzlük) iletisiyle gösterilmez.
    ('constrained_resource_allocation', {'outcome': 'NO_SOLUTION_FOUND', 'proof': None, 'reason': 'heuristic text'},
     'Seçilen yöntem bu koşullarda atama bulamadı; çözümsüzlük kanıtlanmadı.'),
    ('constrained_resource_allocation', {'outcome': 'PROVEN_INFEASIBLE', 'proof': 'complete_exact_search', 'reason': 'cp-sat'},
     'PROVEN_RA_MESSAGE'),
    ('constrained_resource_allocation', {'outcome': 'PROVEN_INFEASIBLE', 'proof': 'structural', 'reason': 'Impossible'},
     'PROVEN_RA_MESSAGE'),
    # Çizelgeleme davranışı değişmedi: önce sunucu gerekçesi, yoksa kanıtlı/kanıtsız sabit ileti.
    ('parallel_machine_scheduling', {'outcome': 'NO_SOLUTION_FOUND', 'reason': 'HEURISTIC_NO_SCHEDULE: x'},
     'HEURISTIC_NO_SCHEDULE: x'),
    ('parallel_machine_scheduling', {'outcome': 'NO_SOLUTION_FOUND'},
     'Seçilen yöntem bu koşullarda plan bulamadı; çözümsüzlük kanıtlanmadı.'),
    ('parallel_machine_scheduling', {'outcome': 'PROVEN_INFEASIBLE'},
     'Bu koşullarda tüm üretim emirleri planlanamıyor.'),
])
def test_infeasible_scenario_message_keeps_proven_and_unproven_apart(family, impact, expected):
    assert _infeasible_reason(family, impact) == expected


def test_ra_heuristic_scenario_packet_renders_unproven_message():
    """Gerçek sunucu paketi: açık classical_heuristic + çözümsüz senaryo → arayüz kanıtsız ileti gösterir."""
    tasks = [f'T{i:02d}' for i in range(16)]
    problem = parse_problem_dict({'problem_id': 'issue-495-ui', 'problem_type': 'constrained_resource_allocation',
        'tasks': tasks, 'resources': ['R1', 'R2', 'R3', 'R4'], 'capacities': {'R1': 6, 'R2': 5, 'R3': 5, 'R4': 6},
        'task_eligibility': {t: ['R2', 'R3'] for t in tasks[:6]}, 'drop_enabled': False,
        'cost_matrix': {t: {'R1': 1.0 + (i % 2), 'R2': 2.0 + (i % 3), 'R3': 3.0, 'R4': 4.0 + (i % 2)}
                        for i, t in enumerate(tasks)}})
    operation = {'type': 'capacity', 'resource': 'R2', 'capacity': 0}
    packet = decision.scenario(problem, operation, 'classical_heuristic')
    assert packet['impact']['outcome'] == 'NO_SOLUTION_FOUND'
    assert _node({'family': problem.problem_type, 'target': 'R2', 'capacity': '0',
                  'packet': packet, 'baseline': problem.to_dict()})['verdict'] == 'OK'
    assert 'kanıtlanmadı' in _infeasible_reason(problem.problem_type, packet['impact'])


def test_app_uses_shared_infeasible_message():
    app_js = (JS.parent / 'app.js').read_text(encoding='utf-8')
    assert 'QITScenario.infeasibleReason(family,data.impact,' in app_js
