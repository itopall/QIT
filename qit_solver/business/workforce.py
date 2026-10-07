"""Build an explainable resource-allocation model from workforce facts.

Skill matching uses Unicode NFKC, collapsed whitespace, and casefold. Names and
skill labels stay as entered for display; normalized forms are used only to
check identity and exact skill equality. No fuzzy matching or LLM is involved.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import math
import re
import unicodedata
from typing import Any

from qit_solver.intake import intake


class WorkforceInputError(ValueError):
    def __init__(self, code: str, message: str, recovery: list[str] | None = None):
        super().__init__(message)
        self.code = code
        self.recovery = recovery or []


def normalize_label(value: str) -> str:
    return ' '.join(unicodedata.normalize('NFKC', value).split()).casefold()


def _label(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 120 or any(ord(c) < 32 for c in value):
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} boş olamaz ve geçerli metin olmalıdır.')
    return ' '.join(value.split())


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)) or isinstance(value, str) and not value.strip():
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} geçerli bir sayı olmalıdır.')
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} geçerli bir sayı olmalıdır.') from exc
    if not number.is_finite() or (number <= 0 if positive else number < 0):
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} {"sıfırdan büyük" if positive else "negatif olmayan"} sonlu bir sayı olmalıdır.')
    return number


def _finite_float(value: Decimal, field: str, *, positive: bool = False) -> float:
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} temsil edilebilir sonlu sayı olmalıdır.') from exc
    if not math.isfinite(number) or (positive and number <= 0):
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} temsil edilebilir sonlu sayı olmalıdır.')
    return number


def _capacity(value: Any) -> int:
    if type(value) is not int or value < 0 or value > 10000:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'İş kapasitesi negatif olmayan tam sayı olmalıdır.')
    return value


def _unique(items: list[str], field: str) -> None:
    normalized = [normalize_label(x) for x in items]
    if len(set(normalized)) != len(normalized):
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} içinde yinelenen ad veya yetkinlik var.')


def _fields(item: Any, allowed: set[str], field: str) -> dict[str, Any]:
    if not isinstance(item, dict) or set(item) != allowed:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{field} alanları eksik veya geçersiz.')
    return item


def _max_assignable(tasks: list[str], eligible: dict[str, list[str]], capacities: dict[str, int]) -> int:
    assigned: dict[str, list[str]] = {name: [] for name in capacities}

    def place(task: str, seen: set[str]) -> bool:
        for worker in eligible[task]:
            if worker in seen:
                continue
            seen.add(worker)
            if len(assigned[worker]) < capacities[worker]:
                assigned[worker].append(task)
                return True
            for previous in list(assigned[worker]):
                if place(previous, seen):
                    assigned[worker].remove(previous)
                    assigned[worker].append(task)
                    return True
        return False

    return sum(place(task, set()) for task in tasks)


def build_workforce_model(facts: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(facts, dict) or set(facts) != {'employees', 'tasks', 'currency'}:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'Çalışanlar, işler ve para birimi gereklidir.')
    employees, tasks = facts['employees'], facts['tasks']
    if not isinstance(employees, list) or not employees or not isinstance(tasks, list) or not tasks:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'En az bir çalışan ve bir iş girin.')
    if len(employees) > 100 or len(tasks) > 100:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'En fazla 100 çalışan ve 100 iş girilebilir.')
    currency = _label(facts['currency'], 'Para birimi')
    if len(currency) > 24 or not re.fullmatch(r'[\w .₺$€-]+', currency, re.UNICODE):
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'Para birimi etiketi geçersiz.')
    parsed_employees = []
    for raw in employees:
        item = _fields(raw, {'name', 'capacity', 'hourly_cost', 'skills'}, 'Çalışan')
        name = _label(item['name'], 'Çalışan adı')
        capacity = _capacity(item['capacity'])
        cost = _decimal(item['hourly_cost'], f'{name} saatlik maliyeti')
        _finite_float(cost, f'{name} saatlik maliyeti')
        if not isinstance(item['skills'], list) or not item['skills'] or len(item['skills']) > 50:
            raise WorkforceInputError('INVALID_BUSINESS_DATA', f'{name} için en az bir yetkinlik girin.')
        skills = [_label(x, 'Yetkinlik') for x in item['skills']]
        _unique(skills, 'Yetkinlikler')
        parsed_employees.append((name, capacity, cost, skills))
    _unique([x[0] for x in parsed_employees], 'Çalışanlar')
    parsed_tasks = []
    for raw in tasks:
        item = _fields(raw, {'name', 'duration_hours', 'required_skill'}, 'İş')
        name = _label(item['name'], 'İş adı')
        duration = _decimal(item['duration_hours'], f'{name} tahmini süresi', positive=True)
        _finite_float(duration, f'{name} tahmini süresi', positive=True)
        required = _label(item['required_skill'], 'Gerekli yetkinlik')
        parsed_tasks.append((name, duration, required))
    _unique([x[0] for x in parsed_tasks], 'İşler')
    resources = [x[0] for x in parsed_employees]
    task_names = [x[0] for x in parsed_tasks]
    capacities = {name: capacity for name, capacity, _, _ in parsed_employees}
    cost_matrix: dict[str, dict[str, float]] = {}
    eligibility: dict[str, list[str]] = {}
    provenance = []
    for task, duration, required in parsed_tasks:
        row: dict[str, float] = {}
        allowed = []
        for employee, _, hourly_cost, skills in parsed_employees:
            match = normalize_label(required) in {normalize_label(skill) for skill in skills}
            amount = hourly_cost * duration if match else None
            if match:
                derived = _finite_float(amount, 'Hesaplanan maliyet')
                row[employee] = derived
                allowed.append(employee)
            provenance.append({'task': task, 'employee': employee, 'hourly_cost': float(hourly_cost),
                               'duration_hours': float(duration), 'derived_cost': float(amount) if match else None,
                               'hourly_cost_decimal': format(hourly_cost.normalize(), 'f'),
                               'duration_hours_decimal': format(duration.normalize(), 'f'),
                               'derived_cost_decimal': format(amount.normalize(), 'f') if match else None,
                               'formula': 'hourly_cost × duration_hours' if match else None,
                               'eligible': match, 'required_skill': required,
                               'matching_skill': next((skill for skill in skills if normalize_label(skill) == normalize_label(required)), None)})
        if not allowed:
            raise WorkforceInputError('MISSING_SKILL', f'{task} işi için gerekli “{required}” yetkinliğine sahip çalışan bulunamadı.',
                                      ['Uygun yetkinliğe sahip çalışan ekleyin.', 'İşin gerekli yetkinliğini düzeltin.',
                                       'Atanmadan bırakma seçeneğini değerlendirmek için doğrudan atama değerleri modunu kullanın.'])
        cost_matrix[task] = row
        eligibility[task] = allowed
    if sum(capacities.values()) < len(task_names) or _max_assignable(task_names, eligibility, capacities) < len(task_names):
        raise WorkforceInputError('CAPACITY_INFEASIBLE', 'Tüm işleri atamak için yeterli uygun çalışan kapasitesi bulunmuyor.',
                                  ['Uygun çalışan kapasitesini artırın.', 'Gerekli yetkinliğe sahip çalışan ekleyin.',
                                   'Atanmadan bırakma seçeneğini değerlendirmek için doğrudan atama değerleri modunu kullanın.'])
    raw = {'problem_id': 'workforce-business-local', 'problem_kind': 'constrained_resource_allocation',
           'objective': 'total_cost', 'tasks': task_names, 'resources': resources,
           'capacities': capacities, 'cost_matrix': cost_matrix, 'task_eligibility': eligibility,
           'drop_enabled': False}
    modeled = intake(raw, strict=True)
    if modeled.status != 'READY' or modeled.canonical_problem is None:
        raise WorkforceInputError('INVALID_BUSINESS_DATA', 'Oluşturulan model doğrulanamadı.')
    return {'status': 'READY', 'canonical_problem': modeled.canonical_problem.to_dict(),
            'provenance': provenance, 'currency': currency,
            'summary': 'QIT tüm işleri gerekli yetkinliğe sahip çalışanlara, çalışan kapasitelerini aşmadan atar ve toplam tahmini işçilik maliyetini en aza indirmeye çalışır.',
            'limitation': 'Bu sonuç yalnızca girilen işçilik maliyeti, süre, yetkinlik ve kapasite bilgilerine göre optimize edilmiştir.'}
