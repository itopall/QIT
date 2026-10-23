"""Task 27B calendar acceptance and an independent integer-time optimum oracle."""
import itertools
import json
import math

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.decision import scenario
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.intake import intake
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (SchedulingCandidate, ScheduledJob, solve_scheduling_exact,
                                   solve_scheduling_heuristic, validate_scheduling_candidate)


def problem(jobs=None, machines=None, durations=None, calendars=None, horizon=10, **extra):
    jobs = jobs or ['J']
    machines = machines or ['M']
    return {'problem_id': 'calendar', 'problem_type': 'parallel_machine_scheduling',
            'jobs': jobs, 'machines': machines,
            'processing_times': durations or {j: {m: 2 for m in machines} for j in jobs},
            'machine_calendars': calendars or {m: {'available': [[0, horizon]]} for m in machines},
            'horizon': horizon, 'time_unit': 'minute', **extra}


def oracle(p):
    """Enumerate all assignments and integer starts; no solver/window helper usage."""
    options = []
    for j in p.jobs:
        job_options = []
        for m in p.eligible(j):
            duration = p.processing_times[j][m]
            for start in range(p.release(j), p.horizon - duration + 1):
                end = start + duration
                if any(a <= start and end <= b for a, b in p.machine_calendars[m]['available']) and not any(
                        start < b and a < end for a, b in p.machine_calendars[m].get('maintenance', [])):
                    job_options.append((j, m, start, end))
        options.append(job_options)
    best = None
    for assignment in itertools.product(*options):
        if any(a[1] == b[1] and a[2] < b[3] and b[2] < a[3]
               for a, b in itertools.combinations(assignment, 2)):
            continue
        value = max(x[3] for x in assignment)
        best = value if best is None else min(best, value)
    return best


def report(p, m, start, end, makespan=None):
    return validate_scheduling_candidate(p, SchedulingCandidate([ScheduledJob('J', m, start, end)], 'exact_reference',
                                                              'OPTIMAL', end if makespan is None else makespan,
                                                              {'method': 'exhaustive_order_and_machine_enumeration'}))


@pytest.mark.parametrize('raw', [
    problem(calendars={'M': {'available': [[3, 7]]}}),
    problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[3, 5]]}}),
    problem(calendars={'M': {'available': [[0, 3], [6, 10]]}}, release_times={'J': 4}, durations={'J': {'M': 3}}),
    problem(jobs=['J1', 'J2'], durations={'J1': {'M': 2}, 'J2': {'M': 3}},
            calendars={'M': {'available': [[0, 2], [4, 7]]}}),
    problem(calendars={'M': {'available': [[0, 2], [2, 5]]}}, durations={'J': {'M': 3}}),
    problem(calendars={'M': {'available': []}}),
    problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[0, 8]]}}, horizon=8),
    problem(calendars={'M': {'available': [[0, 4]]}}, horizon=4, release_times={'J': 3}),
    problem(machines=['M1', 'M2'], durations={'J': {'M1': 3, 'M2': 2}},
            calendars={'M1': {'available': [[0, 2]]}, 'M2': {'available': [[4, 9]]}}),
    problem(machines=['M1', 'M2'], durations={'J': {'M1': 3, 'M2': 3}},
            calendars={'M1': {'available': [[0, 2]]}, 'M2': {'available': [[5, 7]]}}),
    problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[0, 2]]}},
            durations={'J': {'M': 3}}),
])
def test_exact_matches_independent_oracle(raw):
    p = parse_problem_dict(raw)
    assert parse_problem_dict(json.loads(json.dumps(p.to_dict()))) == p
    optimum = oracle(p)
    if optimum is None:
        with pytest.raises(SolverExecutionError, match='NO_FEASIBLE_SCHEDULE'):
            solve_scheduling_exact(p)
        with pytest.raises(SolverExecutionError, match='HEURISTIC_NO_SCHEDULE'):
            solve_scheduling_heuristic(p)
    else:
        exact = solve_scheduling_exact(p)
        assert exact.reported_makespan == optimum
        assert validate_scheduling_candidate(p, exact).validation_status == 'VALID'
        try:
            heuristic = solve_scheduling_heuristic(p)
        except SolverExecutionError as exc:
            assert 'HEURISTIC_NO_SCHEDULE' in str(exc)
        else:
            assert validate_scheduling_candidate(p, heuristic).validation_status == 'VALID'


def test_independent_validator_boundaries():
    p = parse_problem_dict(problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[3, 5]]}}))
    assert report(p, 'M', 1, 3).validation_status == 'VALID'
    assert report(p, 'M', 5, 7).validation_status == 'VALID'
    assert report(p, 'M', 2, 4).validation_status == 'INVALID'
    assert report(p, 'M', 2, 4).error_messages == ["MAINTENANCE_OVERLAP: job 'J', machine 'M', [2,4)"]
    assert report(p, 'M', 5, 7, 7.0000000001).validation_status == 'INVALID'
    assert report(p, 'M', True, 2).validation_status == 'INVALID'
    assert report(p, 'M', 5, 9007199254740992).validation_status == 'INVALID'
    shift = parse_problem_dict(problem(calendars={'M': {'available': [[3, 7]]}}))
    assert report(shift, 'M', 3, 5).validation_status == 'VALID'
    assert report(shift, 'M', 5, 7).validation_status == 'VALID'
    assert report(shift, 'M', 6, 8).validation_status == 'INVALID'
    assert report(shift, 'M', 6, 8).error_messages == ["CALENDAR_WINDOW_VIOLATION: job 'J', machine 'M', [6,8)"]
    both = parse_problem_dict(problem(calendars={'M': {'available': [[0, 5]], 'maintenance': [[3, 5]]}}))
    assert report(both, 'M', 4, 6).error_messages == ["MAINTENANCE_OVERLAP: job 'J', machine 'M', [4,6)"]


@pytest.mark.parametrize('change', [
    lambda d: d.update(machine_calendars={}),
    lambda d: d.update(machine_calendars=None),
    lambda d: d.update(horizon=0),
    lambda d: d.update(time_unit='hour'),
    lambda d: d.update(machine_calendar={}),
    lambda d: d['machine_calendars']['M'].update(available=[[0, 5], [4, 8]]),
    lambda d: d['machine_calendars']['M'].update(maintenance=[[1, 5], [4, 7]]),
    lambda d: d['machine_calendars']['M'].update(available=[[0, True]]),
    lambda d: d['processing_times']['J'].update(M=1.5),
    lambda d: d.update(release_times={'J': 9007199254740992}),
])
def test_invalid_calendar_input(change):
    d = problem()
    change(d)
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(d)


def test_calendar_cannot_be_silently_dropped_by_other_family():
    raw = {'problem_id': 'ra', 'problem_type': 'constrained_resource_allocation',
           'tasks': ['T'], 'resources': ['R'], 'capacities': {'R': 1},
           'cost_matrix': {'T': {'R': 1}}, 'machine_calendars': {'R': {'available': [[0, 1]]}}}
    with pytest.raises(ProblemValidationError, match='Calendar fields'):
        parse_problem_dict(raw)


def test_w03_heuristic_failure_is_not_proof():
    raw = problem(jobs=['A', 'B'], machines=['M0', 'M1', 'M2'], horizon=2,
                  durations={'A': {'M1': 2, 'M2': 2}, 'B': {'M0': 1, 'M1': 1}},
                  calendars={'M0': {'available': [[1, 2]]}, 'M1': {'available': [[0, 2]]},
                             'M2': {'available': [[0, 2]]}},
                  job_eligibility={'A': ['M1', 'M2'], 'B': ['M0', 'M1']}, release_times={'B': 1})
    p = parse_problem_dict(raw)
    exact = scenario(p, {'type': 'machine_unavailable', 'machine': 'M0'}, 'exact_reference')
    assert exact['impact']['outcome'] == 'FEASIBLE'
    assert exact['scenario_problem']['machine_calendars'] == {m: raw['machine_calendars'][m] for m in ('M1', 'M2')}
    assert oracle(parse_problem_dict(exact['scenario_problem'])) == 2
    heuristic = scenario(p, {'type': 'machine_unavailable', 'machine': 'M0'}, 'classical_heuristic')
    assert heuristic['impact']['outcome'] == 'NO_SOLUTION_FOUND'
    assert heuristic['impact']['feasible'] is False


def test_intake_and_api_round_trip():
    raw = problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[3, 5]]}})
    for strict in (True, False):
        modeled = intake(raw, strict=strict)
        assert modeled.status == 'READY'
        assert modeled.canonical_problem.to_dict() == raw
    client = TestClient(app, base_url='http://127.0.0.1')
    model = client.post('/v1/model', json={'problem': raw})
    assert model.status_code == 200
    assert model.json()['canonical_problem'] == raw
    decision = client.post('/v1/decision/solve', json={'problem': raw, 'solver': 'exact_reference'})
    assert decision.status_code == 200
    assert decision.json()['problem'] == raw
    direct = client.post('/v1/solve', json={'problem': raw, 'solver': 'exact_reference'})
    assert direct.status_code == 200
    assert direct.json()['problem'] == raw


def test_bounds_and_safe_integer():
    windows = [[2*i, 2*i+1] for i in range(128)]
    p = parse_problem_dict(problem(calendars={'M': {'available': windows}}, horizon=256,
                                   durations={'J': {'M': 1}}))
    assert len(p.machine_calendars['M']['available']) == 128
    with pytest.raises(ProblemValidationError, match='limit 128'):
        parse_problem_dict(problem(calendars={'M': {'available': windows + [[256, 257]]}}, horizon=257))
    p = parse_problem_dict(problem(calendars={'M': {'available': [[0, 9007199254740991]]}},
                                   horizon=9007199254740991))
    assert validate_scheduling_candidate(p, SchedulingCandidate([ScheduledJob('J', 'M', 9007199254740989, 9007199254740991)],
                                                              'test', reported_makespan=9007199254740991)).is_feasible
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(problem(horizon=9007199254740992))


def test_http_error_codes_and_import_rejection():
    client = TestClient(app, base_url='http://127.0.0.1')
    raw = problem(calendars={'M': {'available': []}})
    assert client.post('/v1/solve', json={'problem': raw, 'solver': 'exact_reference'}).json()['error']['code'] == 'NO_FEASIBLE_SCHEDULE'
    assert client.post('/v1/solve', json={'problem': raw, 'solver': 'classical_heuristic'}).json()['error']['code'] == 'HEURISTIC_NO_SCHEDULE'
    bad = problem()
    bad['machine_calendar'] = {}
    assert client.post('/v1/solve', json={'problem': bad}).json()['error']['code'] == 'INVALID_PROBLEM'
    result = client.post('/v1/business/production/import', files={
        'machines': ('machines.csv', b'name\nM\n', 'text/csv'),
        'jobs': ('jobs.csv', b'name,processing_times,eligible_machines\nJ,"{""M"":2}",M\n', 'text/csv'),
        'calendar': ('calendar.csv', b'machine_id,window_type,start,end\nM,available,0,10\n', 'text/csv')})
    assert result.status_code == 422
    assert result.json()['error']['code'] == 'UNSUPPORTED_CALENDAR_INPUT'


def test_injected_false_exact_is_rejected_and_not_proof():
    from qit_solver.scheduling_service import scheduling_competition, solve_scheduling
    from qit_solver.decision import analyze
    p = parse_problem_dict(problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[3, 5]]}}))
    forged = SchedulingCandidate([ScheduledJob('J', 'M', 2, 4)], 'exact_reference', 'OPTIMAL', 4,
                                 {'method': 'exhaustive_order_and_machine_enumeration', 'search_complete': True})
    comp = scheduling_competition(p, candidate_pool_injected=[forged])
    assert comp.winner_solver is None
    assert comp.candidates[0]['validation_report']['validation_status'] == 'INVALID'
    valid_but_unproven = SchedulingCandidate([ScheduledJob('J', 'M', 0, 2)], 'exact_reference', 'OPTIMAL', 2,
                                            {'method': 'exhaustive_order_and_machine_enumeration', 'search_complete': True})
    result = solve_scheduling(p, 'exact_reference', candidate=valid_but_unproven)
    assert analyze(p, result)['optimality_status'] == 'NOT_PROVEN'


def test_w02_and_draft_calendar_requirement():
    from qit_solver.draft import DeterministicProblemInterpreter
    raw = problem(machines=['M0', 'M1'], calendars={'M0': {'available': [[0, 2]]},
                                                  'M1': {'available': []}}, horizon=2,
                  job_eligibility={'J': ['M0', 'M1']})
    p = parse_problem_dict(raw)
    exact = scenario(p, {'type': 'machine_unavailable', 'machine': 'M0'}, 'exact_reference')
    heuristic = scenario(p, {'type': 'machine_unavailable', 'machine': 'M0'}, 'classical_heuristic')
    assert exact['impact']['outcome'] == 'PROVEN_INFEASIBLE'
    assert heuristic['impact']['outcome'] == 'NO_SOLUTION_FOUND'
    d = DeterministicProblemInterpreter().interpret('M1 bakımı 3–5; tüm işleri mümkün olan en kısa sürede planla',
        {'problem_kind': 'parallel_machine_scheduling', 'objective': 'makespan', 'problem_id': 'draft',
         'jobs': ['J'], 'machines': ['M1'], 'processing_times': {'J': {'M1': 2}}})
    assert d.unsupported_requirements
    assert d.status != 'DRAFT_READY'


def test_total_interval_limit():
    machines = [f'M{i}' for i in range(16)]
    calendar = {m: {'available': [[2*j, 2*j+1] for j in range(128)]} for m in machines}
    raw = problem(machines=machines, durations={'J': {m: 1 for m in machines}},
                  calendars=calendar, horizon=256)
    assert parse_problem_dict(raw).machine_calendars == calendar
    raw['machine_calendars']['M0']['maintenance'] = [[0, 1]]
    with pytest.raises(ProblemValidationError, match='2048'):
        parse_problem_dict(raw)
    maintenance = [[2*j, 2*j+1] for j in range(128)]
    one_machine = problem(calendars={'M': {'available': [[0, 260]], 'maintenance': maintenance}}, horizon=260)
    assert len(parse_problem_dict(one_machine).machine_calendars['M']['maintenance']) == 128
    one_machine['machine_calendars']['M']['maintenance'].append([256, 257])
    with pytest.raises(ProblemValidationError, match='limit 128'):
        parse_problem_dict(one_machine)


def test_cli_and_xlsx_v2_explicit_rejection(tmp_path):
    import subprocess
    import sys
    from io import BytesIO
    from openpyxl import Workbook
    raw = problem(calendars={'M': {'available': [[0, 8]], 'maintenance': [[3, 5]]}})
    path = tmp_path / 'calendar.json'
    path.write_text(json.dumps(raw))
    run = subprocess.run([sys.executable, '-m', 'qit_solver', 'solve', str(path), '--solver', 'exact_reference'],
                         capture_output=True, text=True, check=True)
    assert json.loads(run.stdout)['objective_value'] == 2
    assert json.loads(run.stdout)['problem'] == raw
    book = Workbook()
    book.active.title = 'machines'
    book['machines'].append(['name'])
    book['machines'].append(['M'])
    book.create_sheet('jobs').append(['name', 'processing_times', 'eligible_machines'])
    book['jobs'].append(['J', '{"M":2}', 'M'])
    book.create_sheet('calendar').append(['machine_id', 'window_type', 'start', 'end'])
    book.create_sheet('metadata').append(['schema_version', 'horizon', 'time_unit'])
    blob = BytesIO()
    book.save(blob)
    response = TestClient(app, base_url='http://127.0.0.1').post('/v1/business/production/import',
                                    files={'workbook': ('calendar.xlsx', blob.getvalue(),
                                                        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert response.status_code == 422
    assert response.json()['code'] == 'UNSUPPORTED_CALENDAR_INPUT'


@pytest.mark.parametrize('interval', [[4, 4], [5, 3], [-1, 2], [0, True], [0, 1.5], ['0', 2], [0, None]])
def test_c09_invalid_available_intervals(interval):
    with pytest.raises(ProblemValidationError, match='machine_calendars.*available'):
        parse_problem_dict(problem(calendars={'M': {'available': [interval]}}))
    assert parse_problem_dict(problem(calendars={'M': {'available': []}})).horizon == 10


@pytest.mark.parametrize('calendar', [
    {'available': [[0, 5], [4, 8]]},
    {'available': [[5, 8], [0, 4]]},
    {'available': [[0, 8]], 'maintenance': [[2, 4], [3, 6]]},
    {'available': [[0, 8]], 'maintenance': [[7, 9]]},
    {'available': [[0, 4], [4, 8]], 'maintenance': [[3, 5]]},
])
def test_c10_invalid_overlap_order_or_maintenance(calendar):
    with pytest.raises(ProblemValidationError, match='machine_calendars'):
        parse_problem_dict(problem(calendars={'M': calendar}))


def test_c15_adjacent_shifts_do_not_merge():
    p = parse_problem_dict(problem(calendars={'M': {'available': [[0, 2], [2, 5]]}},
                                   durations={'J': {'M': 3}}, horizon=5))
    good = validate_scheduling_candidate(p, SchedulingCandidate([ScheduledJob('J', 'M', 2, 5)], 'test', reported_makespan=5))
    bad = validate_scheduling_candidate(p, SchedulingCandidate([ScheduledJob('J', 'M', 1, 4)], 'test', reported_makespan=4))
    assert good.validation_status == 'VALID'
    assert bad.validation_status == 'INVALID'
    assert any(x.startswith('CALENDAR_WINDOW_VIOLATION:') for x in bad.error_messages)


@pytest.mark.parametrize('field,value', [('duration', 1.5), ('release', 1.5), ('due', 1.5),
                                          ('duration', 9007199254740992), ('release', True)])
def test_c17_c19_calendar_rejects_fractional_or_unsafe_times(field, value):
    raw = problem()
    if field == 'duration': raw['processing_times']['J']['M'] = value
    elif field == 'release': raw['release_times'] = {'J': value}
    else: raw['due_dates'] = {'J': value}
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(raw)
    if isinstance(value, float) and math.isfinite(value):
        old = {key: item for key, item in raw.items() if key not in ('machine_calendars', 'horizon', 'time_unit')}
        assert parse_problem_dict(old).problem_type == 'parallel_machine_scheduling'


@pytest.mark.parametrize('value', [-1, True, float('nan'), float('inf'), 1.5, 9007199254740992])
def test_c19_all_calendar_time_fields_are_safe(value):
    for target in ('horizon', 'window_start', 'window_end', 'duration', 'release', 'due'):
        raw = problem()
        if target == 'horizon': raw['horizon'] = value
        elif target.startswith('window_'):
            raw['machine_calendars']['M']['available'][0][0 if target.endswith('start') else 1] = value
        elif target == 'duration': raw['processing_times']['J']['M'] = value
        elif target == 'release': raw['release_times'] = {'J': value}
        else: raw['due_dates'] = {'J': value}
        with pytest.raises(ProblemValidationError):
            parse_problem_dict(raw)
    p = parse_problem_dict(problem())
    for start, end, makespan in ((value, 2, 2), (0, value, 2), (0, 2, value)):
        candidate = SchedulingCandidate([ScheduledJob('J', 'M', start, end)], 'test', reported_makespan=makespan)
        assert validate_scheduling_candidate(p, candidate).validation_status == 'INVALID'


def test_c18_horizon_and_exact_makespan_integrity():
    p = parse_problem_dict(problem(horizon=4, release_times={'J': 3}))
    assert report(p, 'M', 3, 5).validation_status == 'INVALID'
    with pytest.raises(SolverExecutionError, match='NO_FEASIBLE_SCHEDULE'):
        solve_scheduling_exact(p)
    with pytest.raises(SolverExecutionError, match='HEURISTIC_NO_SCHEDULE'):
        solve_scheduling_heuristic(p)
    valid = parse_problem_dict(problem())
    for makespan in (2.0000000001, True, None, 9007199254740992):
        result = report(valid, 'M', 0, 2, makespan) if makespan is not None else validate_scheduling_candidate(
            valid, SchedulingCandidate([ScheduledJob('J', 'M', 0, 2)], 'test', reported_makespan=None))
        if makespan is None:
            assert result.objective_integrity_status == 'NOT_REPORTED'
        else:
            assert result.validation_status == 'INVALID'


@pytest.mark.parametrize('key', ['maintenance', 'machine_shifts', 'machine_availability', 'machine_calendar'])
def test_i06_calendar_intent_never_dropped(key):
    raw = {key: {'M': [[1, 3]]}, **{k: v for k, v in problem().items() if k not in ('machine_calendars', 'horizon', 'time_unit')}}
    with pytest.raises(ProblemValidationError, match=key):
        parse_problem_dict(raw)
    for strict in (False, True):
        modeled = intake(raw, strict=strict)
        assert modeled.status == 'INVALID'
        assert key in ' '.join(modeled.classification_reasons)
    response = TestClient(app, base_url='http://127.0.0.1').post('/v1/model', json={'problem': raw, 'strict': False})
    assert response.json()['status'] == 'INVALID'
    unrelated = {**raw, 'tracking_note': 'example'}
    unrelated.pop(key)
    assert intake(unrelated, strict=False).status == 'READY'
    assert intake(unrelated, strict=True).status == 'INVALID'


def test_w04_machine_removal_is_structural_proof():
    p = parse_problem_dict(problem())
    changed = scenario(p, {'type': 'machine_unavailable', 'machine': 'M'}, 'exact_reference')
    assert changed['impact']['outcome'] == 'PROVEN_INFEASIBLE'
    assert changed['impact']['proof'] == 'structural'
    assert changed['impact']['feasible'] is False
    assert changed['scenario'] is None


def test_i01_i02_compare_scenario_and_model_http_round_trip():
    raw = problem(machines=['M1', 'M2'], calendars={'M1': {'available': [[0, 8]], 'maintenance': [[3, 5]]},
                                                    'M2': {'available': [[0, 8]]}},
                  durations={'J': {'M1': 2, 'M2': 3}}, horizon=8)
    client = TestClient(app, base_url='http://127.0.0.1')
    for strict in (False, True):
        modeled = client.post('/v1/model', json={'problem': raw, 'strict': strict})
        assert modeled.status_code == 200
        assert modeled.json()['status'] == 'READY'
        assert modeled.json()['canonical_problem'] == raw
        assert modeled.json()['unconsumed_fields'] == []
    compared = client.post('/v1/decision/compare', json={'problem': raw})
    assert compared.status_code == 200
    assert compared.json()['problem'] == raw
    changed = client.post('/v1/decision/scenario', json={'problem': raw, 'solver': 'exact_reference',
        'operation': {'type': 'machine_unavailable', 'machine': 'M2'}})
    assert changed.status_code == 200
    data = changed.json()
    assert data['scenario_problem']['machine_calendars'] == {'M1': raw['machine_calendars']['M1']}
    assert data['scenario_problem']['horizon'] == raw['horizon']
    assert data['scenario_problem']['time_unit'] == raw['time_unit']
    invalid = problem(calendars={'M': {'available': [[4, 4]]}})
    assert client.post('/v1/model', json={'problem': invalid, 'strict': False}).json()['status'] == 'INVALID'
    assert client.post('/v1/model', json={'problem': invalid, 'strict': True}).json()['status'] == 'INVALID'
    assert client.post('/v1/solve', json={'problem': invalid}).json()['error']['code'] == 'INVALID_PROBLEM'


def test_i08_v1_preserved_and_v2_rejected_on_old_import_path():
    from qit_solver.business.production_import import import_production, template_bytes
    assert import_production(machines=('machines.csv', template_bytes('machines')),
                             jobs=('jobs.csv', template_bytes('jobs')))['valid']
    assert import_production(workbook=('v1.xlsx', template_bytes('excel')))['valid']
    v2_header = b'name,processing_times,eligible_machines,release_time,due_date\nJ,"{""M"":2}",M,,\n'
    invalid = import_production(machines=('machines.csv', b'name\nM\n'), jobs=('jobs.csv', v2_header))
    assert not invalid['valid']
    assert 'UNSUPPORTED_CALENDAR_INPUT' in str(invalid['issues'])
    response = TestClient(app, base_url='http://127.0.0.1').post('/v1/business/production/import', files={
        'machines': ('machines.csv', b'name\nM\n', 'text/csv'),
        'jobs': ('jobs.csv', b'name,processing_times,eligible_machines\nJ,"{""M"":2}",M\n', 'text/csv'),
        'metadata': ('metadata.csv', b'schema_version,horizon,time_unit\n2,10,minute\n', 'text/csv')})
    assert response.status_code == 422
    assert response.json()['error']['code'] == 'UNSUPPORTED_CALENDAR_INPUT'
