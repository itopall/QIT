"""Task 17 file boundary, model equivalence and security checks with real files."""
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from qit_solver.api import app
from qit_solver.business.import_files import MAX_FILE_BYTES, import_workforce, template_bytes
from qit_solver.business.workforce import build_workforce_model
from qit_solver.decision import scenario, solve_and_analyze
from qit_solver.model import parse_problem_dict

FIXTURES = Path(__file__).parent / 'fixtures' / 'workforce_import'


def files():
    return {'employees': ('employees.csv', (FIXTURES / 'employees.csv').read_bytes()),
            'tasks': ('tasks.csv', (FIXTURES / 'tasks.csv').read_bytes())}


def test_csv_excel_manual_model_and_decision_equivalence():
    csv_data = import_workforce(**files())
    excel_data = import_workforce(workbook=('workforce.xlsx', (FIXTURES / 'workforce.xlsx').read_bytes()))
    assert csv_data['valid'] and excel_data['valid']
    assert csv_data['counts'] == excel_data['counts'] == {'employees': 3, 'tasks': 4}
    assert csv_data['facts'] == excel_data['facts']
    canonical = build_workforce_model(csv_data['facts'])['canonical_problem']
    assert canonical == build_workforce_model(excel_data['facts'])['canonical_problem']
    manual_facts = {'currency': 'TL', 'employees': [
        {'name': 'Ahmet', 'capacity': 2, 'hourly_cost': 300, 'skills': ['Montaj', 'Paketleme']},
        {'name': 'Mehmet', 'capacity': 2, 'hourly_cost': 250, 'skills': ['Sevkiyat', 'Paketleme']},
        {'name': 'Ayşe', 'capacity': 2, 'hourly_cost': 350, 'skills': ['Kalite Kontrol', 'Paketleme']}],
        'tasks': [
            {'name': 'Montaj', 'duration_hours': 2, 'required_skill': 'Montaj'},
            {'name': 'Paketleme', 'duration_hours': 1, 'required_skill': 'Paketleme'},
            {'name': 'Kalite Kontrol', 'duration_hours': 1.5, 'required_skill': 'Kalite Kontrol'},
            {'name': 'Sevkiyat', 'duration_hours': 1, 'required_skill': 'Sevkiyat'}]}
    assert canonical == build_workforce_model(manual_facts)['canonical_problem']
    p = parse_problem_dict(canonical)
    exact = solve_and_analyze(p, 'exact_reference')['analysis']
    assert exact['validation_status'] == 'VALID'
    assert exact['objective_value'] == 1625
    assert exact['optimality_status'] == 'PROVEN_MODEL_OPTIMUM'
    impact = scenario(p, {'type': 'capacity', 'resource': 'Mehmet', 'capacity': 1})['impact']
    assert (impact['objective_before'], impact['objective_after'], impact['delta']) == (1625, 1675, 50)
    assert impact['changed_decisions'] == [{'item': 'Paketleme', 'before': 'Mehmet', 'after': 'Ahmet'}]


def test_template_endpoints_and_http_upload():
    with TestClient(app, base_url='http://127.0.0.1') as client:
        for kind, expected in [('employees', 'text/csv'), ('tasks', 'text/csv'), ('excel', 'spreadsheetml')]:
            response = client.get(f'/v1/business/workforce/template/{kind}')
            assert response.status_code == 200 and expected in response.headers['content-type']
            if kind == 'excel':
                assert len(response.content) > 1000
                assert import_workforce(workbook=('template.xlsx', response.content))['valid']
            else:
                assert response.content == template_bytes(kind)
        response = client.post('/v1/business/workforce/import', files={
            'employees': ('employees.csv', files()['employees'][1], 'text/csv'),
            'tasks': ('tasks.csv', files()['tasks'][1], 'text/csv')})
        assert response.status_code == 200 and response.json()['valid']
        assert 'canonical_problem' not in response.json()
        response = client.post('/v1/business/workforce/import', files={'workbook':
            ('workforce.xlsx', (FIXTURES / 'workforce.xlsx').read_bytes(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        assert response.status_code == 200 and response.json()['valid']


@pytest.mark.parametrize('replacement,part,marker', [
    (b'\xff\xfe', 'employees', 'UTF-8'),
    (b'name,capacity,hourly_cost\nAhmet,2,300\n', 'employees', 'Başlıklar'),
    (b'name,capacity,hourly_cost,skills,extra\nAhmet,2,300,Montaj,x\n', 'employees', 'Başlıklar'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,300,Montaj\nahmet,2,250,Montaj\n', 'employees', 'Yinelenen'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,-1,Montaj\n', 'employees', 'hourly_cost'),
    (b'name,capacity,hourly_cost,skills\nAhmet,NaN,300,Montaj\n', 'employees', 'capacity'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,Infinity,Montaj\n', 'employees', 'hourly_cost'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,300,=HYPERLINK(1)\n', 'employees', 'Formül'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,300,"Montaj, =1+1"\n', 'employees', 'Yetkinlikler'),
    (b'name,capacity,hourly_cost,skills\nAhmet,1e1000000,300,Montaj\n', 'employees', 'capacity'),
    (b'name,capacity,hourly_cost,skills\nAhmet,2,300,Montaj\n\n', 'employees', 'Boş veri satırı'),
    (b'name,duration_hours,required_skill\nMontaj,0,Montaj\n', 'tasks', 'duration_hours'),
    (b'name,duration_hours,required_skill\nMontaj,NaN,Montaj\n', 'tasks', 'duration_hours'),
    (b'name,duration_hours,required_skill\nMontaj,,Montaj\n', 'tasks', 'Zorunlu'),
    (b'name,duration_hours,required_skill\nMontaj,2,Kaynak\n', 'tasks', 'yetkinliğine sahip çalışan bulunamadı'),
])
def test_invalid_csv_is_never_partially_accepted(replacement, part, marker):
    incoming = files()
    incoming[part] = (incoming[part][0], replacement)
    if marker == 'UTF-8':
        with pytest.raises(Exception, match=marker):
            import_workforce(**incoming)
    else:
        result = import_workforce(**incoming)
        assert not result['valid'] and result['facts'] is None
        assert marker in str(result['issues'])


def test_unsupported_extension_size_and_row_bounds():
    incoming = files()
    incoming['employees'] = ('employees.txt', incoming['employees'][1])
    with pytest.raises(Exception, match='csv'):
        import_workforce(**incoming)
    incoming = files()
    incoming['employees'] = ('employees.csv', b'x' * (MAX_FILE_BYTES + 1))
    with pytest.raises(Exception, match='1 MB'):
        import_workforce(**incoming)
    incoming = files()
    incoming['employees'] = ('employees.csv', b'name,capacity,hourly_cost,skills\n' + b'A,1,2,B\n' * 101)
    assert '100 veri satırı' in str(import_workforce(**incoming)['issues'])


def test_excel_formula_and_cell_type_rejected():
    for value, marker in [('=1+1', 'formülü'), (True, 'hücre türü')]:
        book = load_workbook(BytesIO((FIXTURES / 'workforce.xlsx').read_bytes()))
        book['employees']['C2'] = value
        out = BytesIO(); book.save(out)
        with pytest.raises(Exception, match=marker):
            import_workforce(workbook=('workforce.xlsx', out.getvalue()))


def test_excel_sheet_contract_and_expanded_size_guard():
    book = load_workbook(BytesIO((FIXTURES / 'workforce.xlsx').read_bytes()))
    book['tasks'].title = 'jobs'
    out = BytesIO(); book.save(out)
    with pytest.raises(Exception, match='employees ve tasks'):
        import_workforce(workbook=('workforce.xlsx', out.getvalue()))
    book = load_workbook(BytesIO((FIXTURES / 'workforce.xlsx').read_bytes()))
    book['tasks']['A102'] = 'fazla'
    out = BytesIO(); book.save(out)
    with pytest.raises(Exception, match='Satır veya sütun sınırı'):
        import_workforce(workbook=('workforce.xlsx', out.getvalue()))
    zip_bytes = BytesIO()
    with ZipFile(zip_bytes, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('xl/worksheets/sheet1.xml', b'x' * 5_000_001)
    with pytest.raises(Exception, match='içerik boyutu'):
        import_workforce(workbook=('workforce.xlsx', zip_bytes.getvalue()))


def test_cell_limit_and_safe_csv_templates():
    incoming = files()
    incoming['employees'] = ('employees.csv', b'name,capacity,hourly_cost,skills\n' + b'A' * 501 + b',2,300,Montaj\n')
    result = import_workforce(**incoming)
    assert result['facts'] is None and '500 karakter' in str(result['issues'])
    for kind in ('employees', 'tasks'):
        text = template_bytes(kind).decode('utf-8-sig')
        assert not any(line.lstrip().startswith(('=', '+', '-', '@')) for line in text.splitlines())


def test_http_rejects_invalid_file_without_model():
    with TestClient(app, base_url='http://127.0.0.1') as client:
        response = client.post('/v1/business/workforce/import', files={
            'employees': ('employees.csv', b'name,capacity,hourly_cost,skills\nAhmet,2,300,Montaj\n', 'text/csv'),
            'tasks': ('tasks.csv', b'name,duration_hours,required_skill\nMontaj,2,Kaynak\n', 'text/csv')})
    assert response.status_code == 422
    assert response.json()['facts'] is None
    assert 'Kaynak' in str(response.json()['issues'])


def test_http_rejects_oversize_upload():
    with TestClient(app, base_url='http://127.0.0.1') as client:
        response = client.post('/v1/business/workforce/import', files={
            'employees': ('employees.csv', b'x' * (MAX_FILE_BYTES + 1), 'text/csv'),
            'tasks': ('tasks.csv', files()['tasks'][1], 'text/csv')})
    assert response.status_code == 422
    assert '1 MB' in str(response.json()['issues'])
