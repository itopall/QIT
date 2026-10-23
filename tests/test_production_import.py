"""Task 18 import boundary and canonical scheduling regression."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from qit_solver.api import app
from qit_solver.business.import_files import MAX_FILE_BYTES
from qit_solver.business.production_import import import_production, template_bytes
from qit_solver.decision import scenario, solve_and_analyze
from qit_solver.intake import intake


def sample():
    return {'machines': ('machines.csv', template_bytes('machines')),
            'jobs': ('jobs.csv', template_bytes('jobs'))}


def model(data):
    raw = {'problem_id': 'web-local', 'problem_kind': 'parallel_machine_scheduling', 'objective': 'makespan',
           'machines': [x['name'] for x in data['machines']], 'jobs': [x['name'] for x in data['jobs']],
           'processing_times': {x['name']: x['processing_times'] for x in data['jobs']},
           'job_eligibility': {x['name']: x['eligible_machines'] for x in data['jobs']}}
    raw['job_eligibility'] = {j: m for j, m in raw['job_eligibility'].items() if m != raw['machines']}
    if not raw['job_eligibility']:
        del raw['job_eligibility']
    result = intake(raw, strict=True)
    assert result.status == 'READY'
    return result.canonical_problem.to_dict()


def test_csv_excel_manual_canonical_and_decision():
    csv_data = import_production(**sample())
    excel_data = import_production(workbook=('production.xlsx', template_bytes('excel')))
    assert csv_data['valid'] and excel_data['valid']
    assert csv_data['counts'] == excel_data['counts'] == {'machines': 3, 'jobs': 3}
    assert model(csv_data) == model(excel_data)
    manual = {'machines': [{'name': 'CNC-1'}, {'name': 'CNC-2'}, {'name': 'Lazer-1'}],
              'jobs': [
                  {'name': 'Parça-A', 'processing_times': {'Lazer-1': 9}, 'eligible_machines': ['Lazer-1']},
                  {'name': 'Parça-B', 'processing_times': {'CNC-1': 6, 'CNC-2': 6}, 'eligible_machines': ['CNC-1', 'CNC-2']},
                  {'name': 'Parça-C', 'processing_times': {'CNC-1': 4, 'CNC-2': 4}, 'eligible_machines': ['CNC-1', 'CNC-2']}]}
    assert model(csv_data) == model(manual)
    problem = intake(model(csv_data)).canonical_problem
    baseline = solve_and_analyze(problem, 'exact_reference')
    assert baseline['analysis']['validation_status'] == 'VALID'
    assert baseline['analysis']['metrics']['makespan'] == 9
    assert baseline['analysis']['metrics']['machines']
    what_if = scenario(problem, {'type': 'machine_unavailable', 'machine': 'CNC-1'})
    assert what_if['impact']['feasible']
    assert what_if['impact']['objective_after'] >= 9
    assert what_if['scenario']['analysis']['validation_status'] == 'VALID'


@pytest.mark.parametrize('part,replacement,marker', [
    ('machines', b'name\n', 'En az bir'),
    ('machines', b'name\nCNC-1\ncnc-1\n', 'Yinelenen'),
    ('machines', b'wrong\nCNC-1\n', 'Ba\u015fl\u0131klar'),
    ('machines', b'name,extra\nCNC-1,x\n', 'Ba\u015fl\u0131klar'),
    ('machines', b'name\n=1+1\n', 'Form\u00fcl'),
    ('jobs', b'name,processing_times,eligible_machines\nParca-A,,CNC-1\n', 'Zorunlu'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":0}",CNC-1\n', 'processing_times'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":NaN}",CNC-1\n', 'processing_times'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":Infinity}",CNC-1\n', 'processing_times'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":2}",\n', 'Zorunlu'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""X"":2}",X\n', 'Tan\u0131mlanmam\u0131\u015f'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":2}",CNC-2\n', 'tam e\u015fle\u015f'),
    ('jobs', b'name,processing_times,eligible_machines\nA,"{""CNC-1"":2}",CNC-1\nA,"{""CNC-1"":3}",CNC-1\n', 'Yinelenen'),
])
def test_bad_rows_never_approved(part, replacement, marker):
    files = sample();files[part] = (files[part][0], replacement)
    result = import_production(**files)
    assert not result['valid'] and marker in str(result['issues'])
    assert any(x['row'] is not None for x in result['issues'])


def test_bad_files_and_bounds():
    files=sample();files['machines']=('machines.csv',b'\xff')
    with pytest.raises(Exception, match='UTF-8'):
        import_production(**files)
    files=sample();files['jobs']=('jobs.txt',files['jobs'][1])
    with pytest.raises(Exception, match='csv'):
        import_production(**files)
    files=sample();files['jobs']=('jobs.csv',b'x'*(MAX_FILE_BYTES+1))
    with pytest.raises(Exception, match='1 MB'):
        import_production(**files)
    files=sample();files['machines']=('machines.csv',b'name\n'+b'M\n'*101)
    assert '100 veri sat\u0131r\u0131' in str(import_production(**files)['issues'])
    with pytest.raises(Exception, match='xlsx'):
        import_production(workbook=('bad.xlsx',b'garbage'))
    archive=BytesIO()
    with ZipFile(archive,'w',ZIP_DEFLATED) as zipfile:
        zipfile.writestr('xl/worksheets/sheet1.xml',b'x'*5_000_001)
    with pytest.raises(Exception, match='i\u00e7erik boyutu'):
        import_production(workbook=('big.xlsx',archive.getvalue()))


def test_excel_formula_and_type():
    for value, marker in [('=1+1','form\u00fcl\u00fc'),(True,'h\u00fccre t\u00fcr\u00fc')]:
        book=load_workbook(BytesIO(template_bytes('excel')))
        book['jobs']['B2']=value
        stream=BytesIO();book.save(stream)
        with pytest.raises(Exception,match=marker):
            import_production(workbook=('production.xlsx',stream.getvalue()))


def _template_workbook_content(data):
    book = load_workbook(BytesIO(data), data_only=False)
    assert book.sheetnames == ['machines', 'jobs']
    assert book.properties.creator == 'openpyxl'
    assert book.properties.title is None
    assert book.properties.description is None
    assert book.properties.subject is None
    assert book.properties.created is not None
    assert book.properties.modified is not None
    content = []
    for sheet in book:
        assert sheet.sheet_state == 'visible'
        assert sheet.freeze_panes == 'A2'
        assert {column: sheet.column_dimensions[column].width for column in 'ABC'} == {
            'A': 23, 'B': 44, 'C': 28,
        }
        content.append(tuple(tuple((cell.value, cell.data_type) for cell in row)
                             for row in sheet.iter_rows()))
    return tuple(content)


def test_http_templates_upload_and_no_model_from_preview():
    with TestClient(app, base_url='http://127.0.0.1') as client:
        for kind in ('machines','jobs','excel'):
            response=client.get('/v1/business/production/template/'+kind)
            assert response.status_code==200
            if kind == 'excel':
                expected = (
                    ((('name', 's'),), (('CNC-1', 's'),), (('CNC-2', 's'),), (('Lazer-1', 's'),)),
                    ((('name', 's'), ('processing_times', 's'), ('eligible_machines', 's')),
                     (('Parça-A', 's'), ('{"Lazer-1":9}', 's'), ('Lazer-1', 's')),
                     (('Parça-B', 's'), ('{"CNC-1":6,"CNC-2":6}', 's'), ('CNC-1,CNC-2', 's')),
                     (('Parça-C', 's'), ('{"CNC-1":4,"CNC-2":4}', 's'), ('CNC-1,CNC-2', 's'))),
                )
                assert _template_workbook_content(response.content) == expected
                assert _template_workbook_content(response.content) == _template_workbook_content(template_bytes(kind))
            else:
                assert response.content == template_bytes(kind)
        files=sample()
        response=client.post('/v1/business/production/import',files={k:(v[0],v[1]) for k,v in files.items()})
        assert response.status_code==200 and response.json()['valid']
        assert 'canonical_problem' not in response.json()
        response=client.post('/v1/business/production/import',files={'workbook':('production.xlsx',template_bytes('excel'))})
        assert response.status_code==200 and response.json()['valid']
        response=client.post('/v1/business/production/import',files={'workbook':('bad.xlsx',b'garbage')})
        assert response.status_code==422 and not response.json()['valid']


def test_excel_template_content_change_is_detected():
    original = template_bytes('excel')
    changed = load_workbook(BytesIO(original))
    changed['jobs']['B2'] = '{"Lazer-1":10}'
    output = BytesIO()
    changed.save(output)
    with pytest.raises(AssertionError):
        assert _template_workbook_content(output.getvalue()) == _template_workbook_content(original)
