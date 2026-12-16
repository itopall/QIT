"""Deterministic decision support over independently validated solver outputs."""
from __future__ import annotations

import copy
import math
from typing import Any

from qit_solver.exceptions import (InfeasibleAllocationError, ProblemValidationError, SolutionValidationError, SolverExecutionError,
                                   is_heuristic_no_allocation)
from qit_solver.model import ResourceAllocationProblem, is_finite_number, parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status
from qit_solver.scheduling import (SchedulingProblem, ScheduledJob, SchedulingCandidate, tardy_jobs_optimality_scope,
                                   validate_scheduling_candidate)
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


def _fmt(value: float) -> str:
    return f"{value:g}"


def _pct(numerator: float, denominator: float) -> float | None:
    return round(100 * numerator / denominator, 1) if denominator else None


def analyze(problem: ResourceAllocationProblem | SchedulingProblem, result: Any) -> dict[str, Any]:
    """Reject mismatched/invalid results and return facts derived from the canonical problem."""
    if not hasattr(result, 'to_dict'):
        raise SolutionValidationError('Analysis requires a validated service result')
    data = result.to_dict()
    if data.get('problem_id') != problem.problem_id or data.get('problem_type') != problem.problem_type or data.get('validation_status') != 'VALID':
        raise SolutionValidationError('Result does not identify a valid solution for this canonical problem')
    solver = data.get('selected_solver') or data.get('solver_id')
    if isinstance(problem, ResourceAllocationProblem):
        assignment = data.get('assignment') or data.get('solution')
        report = validate_candidate_solution(problem, CandidateAssignment(assignment=assignment, solver_reported_objective=data.get('objective_value'), solver_id=solver))
        if report.validation_status != 'VALID' or not math.isclose(report.recalculated_objective, data.get('objective_value'), abs_tol=1e-9):
            raise SolutionValidationError('Result failed independent resource validation')
        entries = [{'task': t, 'resource': assignment[t], 'cost': problem.get_cost(t, assignment[t]),
                    'dropped': assignment[t] == problem.drop_option} for t in problem.tasks]
        usage = [{'resource': r, 'used': report.resource_usage[r], 'capacity': problem.capacities[r],
                  'remaining': problem.capacities[r] - report.resource_usage[r],
                  'utilization_percent': _pct(report.resource_usage[r], problem.capacities[r]),
                  'binding': report.resource_usage[r] == problem.capacities[r]} for r in problem.resources]
        dropped = [x for x in entries if x['dropped']]
        metrics = {'assignments': entries, 'resources': usage, 'dropped_tasks': dropped,
                   'assigned_count': len(entries) - len(dropped), 'cost_terms': [x['cost'] for x in entries]}
        summary = [f"Çözüm geçerli. Toplam maliyet: {_fmt(report.recalculated_objective)}.",
                   f"{metrics['assigned_count']}/{len(entries)} görev kaynaklara atanmıştır."]
        full = [x['resource'] for x in usage if x['binding']]
        if full:
            summary.append(', '.join(full) + ' kapasitesi tamamen kullanılmaktadır.')
        if dropped:
            summary.append(f"{len(dropped)} görev bırakılmıştır.")
        objective_name = 'total_cost'
    else:
        raw = data.get('solution')
        if not isinstance(raw, list):
            raise SolutionValidationError('Missing schedule')
        try:
            jobs = [ScheduledJob(x['job_id'], x['machine_id'], x['start_time'], x['completion_time'],
                                 operation_id=x.get('operation_id'), setup_time=x.get('setup_time')) for x in raw]
        except (TypeError, KeyError) as exc:
            raise SolutionValidationError('Malformed schedule') from exc
        candidate = SchedulingCandidate(
            jobs, solver, reported_makespan=data.get('objective_value'),
            objective_name=data.get('objective_name', 'makespan'),
            reported_objective=data.get('objective_value')
        )
        report = validate_scheduling_candidate(problem, candidate)
        if report.validation_status != 'VALID':
            raise SolutionValidationError('Result failed independent schedule validation')
        # report.recalculated_objective is the value of the requested objective function,
        # which is not necessarily makespan (e.g. min_total_tardiness, min_weighted_tardiness).
        # Calculate real makespan from verified operation completion times.
        real_makespan = max((x.completion_time for x in jobs), default=0.0)
        if hasattr(report, 'metrics') and report.metrics and report.metrics.get('makespan') is not None:
            real_makespan = report.metrics['makespan']
        makespan = real_makespan
        is_multi = problem.has_multi_operations()
        entries = []
        for x in jobs:
            target_id = x.operation_id or x.job_id
            if is_multi and problem.operations and target_id in problem.operations:
                dur = problem.operations[target_id].processing_times.get(x.machine_id, x.completion_time - x.start_time)
            elif problem.processing_times and x.job_id in problem.processing_times:
                dur = problem.processing_times[x.job_id].get(x.machine_id, x.completion_time - x.start_time)
            else:
                dur = x.completion_time - x.start_time

            op_s_time = x.setup_time
            if op_s_time is None and hasattr(report, 'metrics') and report.metrics:
                op_s_time = report.metrics.get('op_setup_times', {}).get(target_id, 0.0)
            if op_s_time is None:
                op_s_time = 0.0

            setup_start = (x.start_time - op_s_time) if op_s_time > 0 else None
            due_date = problem.due_dates.get(x.job_id) if problem.due_dates else None
            tardiness = report.metrics.get('job_tardiness', {}).get(x.job_id, 0.0) if hasattr(report, 'metrics') and report.metrics else 0.0
            weight = problem.priority_weight(x.job_id) if hasattr(problem, 'priority_weight') else 1.0

            entry: dict[str, Any] = {
                'job': x.job_id,
                'machine': x.machine_id,
                'start': x.start_time,
                'finish': x.completion_time,
                'duration': dur,
            }
            if x.operation_id is not None:
                entry['operation_id'] = x.operation_id
            if op_s_time > 0:
                entry['setup_time'] = op_s_time
                entry['setup_start'] = setup_start
            if due_date is not None:
                entry['due_date'] = due_date
                entry['tardiness'] = tardiness
                entry['tardy'] = tardiness > 0
            if weight != 1.0 or (problem.priority_weights is not None and x.job_id in problem.priority_weights):
                entry['priority'] = weight
            entries.append(entry)

        machines = []
        for m in problem.machines:
            sequence = sorted((x for x in entries if x['machine'] == m), key=lambda x: (x['start'], x['finish'], x['job']))
            busy = sum(x['duration'] for x in sequence)
            m_setup = sum(x.get('setup_time', 0.0) for x in sequence)
            maint = []
            avail = []
            if problem.machine_calendars and m in problem.machine_calendars:
                maint = problem.machine_calendars[m].get('maintenance', [])
                avail = problem.machine_calendars[m].get('available', [])
            mac_data: dict[str, Any] = {
                'machine': m,
                'sequence': sequence,
                'busy_time': busy,
                'setup_time': m_setup,
                'idle_time': max(0.0, makespan - busy - m_setup),
                'utilization_percent': _pct(busy + m_setup, makespan),
            }
            if maint:
                mac_data['maintenance_windows'] = maint
            if avail:
                mac_data['available_windows'] = avail
            machines.append(mac_data)

        metrics = {
            'jobs': entries,
            'machines': machines,
            'makespan': makespan,
            'total_tardiness': report.metrics.get('total_tardiness') if hasattr(report, 'metrics') and report.metrics else None,
            'weighted_tardiness': report.metrics.get('weighted_tardiness') if hasattr(report, 'metrics') and report.metrics else None,
            'tardy_jobs_count': report.metrics.get('tardy_jobs_count', 0) if hasattr(report, 'metrics') and report.metrics else 0,
            'total_setup_time': report.metrics.get('total_setup_time') if hasattr(report, 'metrics') and report.metrics else None,
            'setup_times_by_machine': report.metrics.get('setup_times_by_machine') if hasattr(report, 'metrics') and report.metrics else None,
            'op_setup_times': report.metrics.get('op_setup_times') if hasattr(report, 'metrics') and report.metrics else None,
            'time_unit': getattr(problem, 'time_unit', None),
            'horizon': getattr(problem, 'horizon', None),
        }
        objective_name = getattr(report, 'objective_name', 'makespan') or 'makespan'
        summary = [f"Çözüm geçerli. Tüm işler {_fmt(makespan)} zaman biriminde tamamlanmaktadır."]
        summary += [f"{m['machine']} kullanım oranı %{_fmt(m['utilization_percent'])}." for m in machines]
        if objective_name == 'min_tardy_jobs':
            summary.append(f"Seçili amaç fonksiyonu (min_tardy_jobs): {_fmt(report.recalculated_objective)} iş teslim tarihinden sonra bitiyor; eşit sayıda geciken iş veren planlar arasında toplam gecikmesi küçük olan seçilir.")
        elif objective_name != 'makespan':
            summary.append(f"Seçili amaç fonksiyonu ({objective_name}): {_fmt(report.recalculated_objective)}.")
        if metrics.get('total_tardiness') is not None and metrics['total_tardiness'] > 0:
            summary.append(f"Toplam gecikme: {_fmt(metrics['total_tardiness'])} zaman birimi ({metrics['tardy_jobs_count']} iş teslim tarihini aşıyor).")
        if metrics.get('total_setup_time') is not None and metrics['total_setup_time'] > 0:
            summary.append(f"Toplam hazırlık/setup süresi: {_fmt(metrics['total_setup_time'])} zaman birimi.")
    # Shared proof rule: a caller supplied candidate or a bare solver name never proves optimality.
    proven = proof_status(problem, result, report) == PROVEN_OPTIMAL
    scope = optimality_scope(problem, objective_name)
    optimality = 'PROVEN_MODEL_OPTIMUM' if proven else 'NOT_PROVEN'
    summary.append('Bu çözüm mevcut matematiksel model için optimaldir.' if proven else 'Geçerli bir çözüm bulundu; global optimum olduğu kanıtlanmamıştır.')
    if proven and objective_name == 'min_tardy_jobs':
        # The proof covers the tardy-job count; the tie-breaker only when the solver proved that stage too.
        tie_proven = (data.get('metadata') or {}).get('tie_breaker_status') == 'PROVEN_OPTIMAL'
        summary.append(tardy_jobs_optimality_scope(True, tie_proven)['proven_optimality_scope_tr'])
    if scope['not_enforced_input_fields']:
        summary.append(scope['statement_tr'])
    return {'problem_id': problem.problem_id, 'problem_type': problem.problem_type, 'solver': solver,
            'validation_status': 'VALID', 'objective_name': objective_name,
            'objective_value': report.recalculated_objective, 'optimality_status': optimality,
            'optimality_scope': scope,
            'quantum_status': 'EXPERIMENTAL_ONLY' if solver == 'quantum_local' else None,
            'summary': summary, 'metrics': metrics}


def solve_and_analyze(problem: Any, solver_id: str = 'auto', **kwargs: Any) -> dict[str, Any]:
    result = solve(problem, solver_id=solver_id, **kwargs)
    return {'problem': problem.to_dict(), 'result': result.to_dict(), 'analysis': analyze(problem, result)}


def compare_solvers(problem: Any, **kwargs: Any) -> dict[str, Any]:
    # Existing competition plan enforces exact safety and independently validates candidates.
    result = solve(problem, solver_id='compare', **kwargs)
    data = result.to_dict()
    comp = data['metadata']['competition']
    candidates = comp['candidates']
    objectives = [x['recalculated_objective'] for x in candidates if x.get('is_accepted')]
    best = min(objectives) if objectives else None
    rows = []
    for x in candidates:
        valid = bool(x.get('is_accepted'))
        obj = x.get('recalculated_objective') if valid else None
        gap = obj - best if valid and best is not None else None
        rows.append({'solver': x['solver_id'], 'valid': valid, 'objective': obj, 'gap': gap,
                     'gap_percent': _pct(gap, abs(best)) if gap is not None and best else None,
                     'status': 'VALID' if valid else x.get('execution_error') or x.get('rejection_reason') or 'INVALID'})
    skipped = comp.get('skipped_solvers') or comp.get('execution_plan', {}).get('skipped_solvers', {})
    for sid, reason in skipped.items():
        rows.append({'solver': sid, 'valid': False, 'objective': None, 'gap': None, 'gap_percent': None, 'status': 'SKIPPED: ' + reason})
    return {'problem': problem.to_dict(), 'best_valid_objective': best, 'winner_solver': comp.get('winner_solver'),
            'rows': rows, 'quantum_included': False}


def scenario_problem(problem: Any, operation: dict[str, Any]) -> Any:
    data = copy.deepcopy(problem.to_dict())
    op_type = operation.get('type')
    if isinstance(problem, ResourceAllocationProblem) and op_type == 'capacity':
        resource, capacity = operation.get('resource'), operation.get('capacity')
        if resource not in problem.resources or not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 0:
            raise ProblemValidationError('Scenario capacity must be a non-negative integer for a known resource')
        data['capacities'][resource] = capacity
    elif isinstance(problem, SchedulingProblem) and op_type == 'machine_unavailable':
        machine = operation.get('machine')
        if machine not in problem.machines:
            raise ProblemValidationError('Scenario machine must be known')
        if len(problem.machines) == 1:
            return None
        data['machines'].remove(machine)
        if isinstance(problem, SchedulingProblem) and problem.machine_calendars is not None:
            data['machine_calendars'].pop(machine, None)
        if data.get('processing_times'):
            for row in data['processing_times'].values():
                row.pop(machine, None)
        if data.get('operations'):
            for op_val in data['operations'].values():
                if isinstance(op_val, dict):
                    op_val.get('processing_times', {}).pop(machine, None)
                    if op_val.get('eligible_machines') and machine in op_val['eligible_machines']:
                        op_val['eligible_machines'] = [m for m in op_val['eligible_machines'] if m != machine]
                        if not op_val['eligible_machines']:
                            return None
        if not problem.has_multi_operations():
            eligibility = {j: [m for m in problem.eligible(j) if m != machine] for j in problem.jobs}
            if any(not value for value in eligibility.values()):
                return None
            data['job_eligibility'] = eligibility
    elif isinstance(problem, SchedulingProblem) and op_type in ('maintenance_window', 'machine_maintenance'):
        machine = operation.get('machine')
        start = operation.get('start')
        end = operation.get('end')
        if machine not in problem.machines:
            raise ProblemValidationError('Scenario machine must be known')
        if problem.machine_calendars is None or machine not in problem.machine_calendars:
            raise ProblemValidationError('Maintenance window scenario requires problem to have machine_calendars')
        if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool) or start < 0 or end <= start:
            raise ProblemValidationError('Maintenance window requires integer 0 <= start < end')
        if problem.horizon is not None and end > problem.horizon:
            raise ProblemValidationError('Maintenance window exceeds problem horizon')
        cal = data['machine_calendars'][machine]
        available = cal.get('available', [])
        # New maintenance interval must fit completely within an existing available interval
        if not any(a_s <= start < end <= a_e for a_s, a_e in available):
            raise ProblemValidationError(
                f'Maintenance window [{start}, {end}] does not fit within any available calendar interval for machine {machine!r}'
            )
        # Check overlap with existing maintenance intervals
        for m_s, m_e in cal.get('maintenance', []):
            if not (end <= m_s or start >= m_e):
                raise ProblemValidationError(
                    f'Maintenance window [{start}, {end}] overlaps with existing maintenance [{m_s}, {m_e}] on machine {machine!r}'
                )
        maint_list = list(cal.get('maintenance', []))
        maint_list.append([start, end])
        cal['maintenance'] = sorted(maint_list, key=lambda x: (x[0], x[1]))
    elif isinstance(problem, SchedulingProblem) and op_type == 'due_date':
        job = operation.get('job')
        due = operation.get('due_date')
        if job not in problem.jobs:
            raise ProblemValidationError(f'Scenario job {job!r} must be known')
        if not is_finite_number(due) or due < 0:
            raise ProblemValidationError('Scenario due_date must be a non-negative finite number')
        if problem.machine_calendars is not None and not isinstance(due, int):
            raise ProblemValidationError('Scenario due_date must be an integer for calendar problems')
        if data.get('due_dates') is None:
            data['due_dates'] = {}
        data['due_dates'][job] = int(due) if isinstance(due, int) else float(due)
    elif isinstance(problem, SchedulingProblem) and op_type in ('priority_weight', 'weight'):
        job = operation.get('job')
        w = operation.get('weight') if 'weight' in operation else operation.get('priority_weight')
        if job not in problem.jobs:
            raise ProblemValidationError(f'Scenario job {job!r} must be known')
        if not is_finite_number(w) or w <= 0:
            raise ProblemValidationError('Scenario priority weight must be a positive finite number')
        if data.get('priority_weights') is None:
            data['priority_weights'] = {}
        data['priority_weights'][job] = float(w)
    elif isinstance(problem, SchedulingProblem) and op_type in ('processing_time', 'duration'):
        job = operation.get('job')
        op_id = operation.get('operation_id')
        machine = operation.get('machine')
        dur = operation.get('duration') if 'duration' in operation else operation.get('processing_time')
        if machine not in problem.machines:
            raise ProblemValidationError(f'Scenario machine {machine!r} must be known')
        if not is_finite_number(dur) or dur <= 0:
            raise ProblemValidationError('Scenario duration must be a positive finite number')
        if problem.machine_calendars is not None and not isinstance(dur, int):
            raise ProblemValidationError('Scenario duration must be a positive integer for calendar problems')
        val = int(dur) if isinstance(dur, int) else float(dur)
        if data.get('operations'):
            target_op = op_id or job
            if target_op not in data['operations']:
                raise ProblemValidationError(f'Scenario operation {target_op!r} must be known')
            op_dict = data['operations'][target_op]
            if 'processing_times' not in op_dict:
                op_dict['processing_times'] = {}
            op_dict['processing_times'][machine] = val
        else:
            if job not in problem.jobs:
                raise ProblemValidationError(f'Scenario job {job!r} must be known')
            if 'processing_times' not in data:
                data['processing_times'] = {}
            if job not in data['processing_times']:
                data['processing_times'][job] = {}
            data['processing_times'][job][machine] = val
    elif isinstance(problem, SchedulingProblem) and op_type == 'setup_time':
        from_fam = operation.get('from_family')
        to_fam = operation.get('to_family')
        s_time = operation.get('setup_time')
        machine = operation.get('machine')
        if not from_fam or not to_fam:
            raise ProblemValidationError('from_family and to_family required for setup_time scenario')
        if not is_finite_number(s_time) or s_time < 0:
            raise ProblemValidationError('setup_time must be a non-negative finite number')
        if problem.machine_calendars is not None and not isinstance(s_time, int):
            raise ProblemValidationError('setup_time must be a non-negative integer for calendar problems')
        val = int(s_time) if isinstance(s_time, int) else float(s_time)
        if data.get('setup_times') is None:
            data['setup_times'] = {}
        if machine:
            if machine not in problem.machines:
                raise ProblemValidationError(f'Unknown machine {machine!r}')
            if machine not in data['setup_times']:
                data['setup_times'][machine] = {}
            if from_fam not in data['setup_times'][machine]:
                data['setup_times'][machine][from_fam] = {}
            data['setup_times'][machine][from_fam][to_fam] = val
        else:
            if from_fam not in data['setup_times']:
                data['setup_times'][from_fam] = {}
            data['setup_times'][from_fam][to_fam] = val
    else:
        raise ProblemValidationError('Unsupported scenario operation')
    return parse_problem_dict(data)


def scenario(problem: Any, operation: dict[str, Any], solver_id: str = 'auto', **kwargs: Any) -> dict[str, Any]:
    baseline = solve_and_analyze(problem, solver_id, **kwargs)
    try:
        modified = scenario_problem(problem, operation)
    except ProblemValidationError as exc:
        if 'Impossible problem' not in str(exc):
            raise
        return {'baseline': baseline, 'operation': copy.deepcopy(operation), 'scenario': None, 'impact': {'feasible': False, 'outcome': 'PROVEN_INFEASIBLE', 'proof': 'structural', 'message': 'Bu senaryoda geçerli çözüm bulunamadı.', 'reason': str(exc)}}
    if modified is None:
        return {'baseline': baseline, 'operation': copy.deepcopy(operation), 'scenario': None, 'impact': {'feasible': False, 'outcome': 'PROVEN_INFEASIBLE', 'proof': 'structural', 'message': 'Bu senaryoda geçerli çözüm bulunamadı.', 'reason': 'En az bir iş için uygun makine kalmadı.'}}
    try:
        changed = solve_and_analyze(modified, solver_id, **kwargs)
    except SolverExecutionError as exc:
        # A scenario with no feasible assignment is a legitimate outcome.
        # #495, #496: kanıtlı çözümsüzlük önce türüyle (InfeasibleAllocationError: exact_reference, cp_sat,
        # sezgiselin yapısal kanıtı) tanınır; ileti belirteçleri yalnız kanıtsız başarısızlığı ayırır.
        if isinstance(exc, InfeasibleAllocationError) or 'NO_FEASIBLE_SCHEDULE' in str(exc):
            outcome = 'PROVEN_INFEASIBLE'
        elif is_heuristic_no_allocation(exc) or any(token in str(exc) for token in ('HEURISTIC_NO_SCHEDULE', 'No feasible', 'no valid candidate', 'No valid')):
            outcome = 'NO_SOLUTION_FOUND'
        else:
            raise
        return {'baseline': baseline, 'operation': copy.deepcopy(operation), 'scenario_problem': modified.to_dict(), 'scenario': None,
                'impact': {'feasible': False, 'outcome': outcome, 'proof': 'complete_exact_search' if outcome == 'PROVEN_INFEASIBLE' else None,
                           'message': 'Bu senaryoda geçerli çözüm bulunamadı.', 'reason': str(exc)}}
    if changed['problem'] != modified.to_dict() or changed['analysis']['validation_status'] != 'VALID':
        raise SolutionValidationError('Scenario result does not match the modified canonical problem')
    if isinstance(modified, ResourceAllocationProblem):
        usage = {row['resource']: row for row in changed['analysis']['metrics']['resources']}
        target = operation['resource']
        if (modified.capacities[target] != operation['capacity'] or target not in usage
                or usage[target]['capacity'] != operation['capacity']
                or usage[target]['used'] > operation['capacity']):
            raise SolutionValidationError('Scenario result exceeds requested capacity')
        if (set(usage) != set(modified.resources)
                or any(usage[r]['capacity'] != modified.capacities[r]
                       or usage[r]['used'] > modified.capacities[r] for r in modified.resources)):
            raise SolutionValidationError('Scenario result exceeds a canonical capacity')
    elif operation.get('type') == 'machine_unavailable' and operation['machine'] in changed['problem']['machines']:
        raise SolutionValidationError('Unavailable machine remains in scenario result')
    old = baseline['analysis']; new = changed['analysis']
    delta = new['objective_value'] - old['objective_value']
    if isinstance(problem, ResourceAllocationProblem):
        old_map = {x['task']: x['resource'] for x in old['metrics']['assignments']}
        new_map = {x['task']: x['resource'] for x in new['metrics']['assignments']}
        differences = [{'item': t, 'before': old_map[t], 'after': new_map[t]} for t in problem.tasks if old_map[t] != new_map[t]]
    else:
        old_map = {x['job']: x for x in old['metrics']['jobs']}
        new_map = {x['job']: x for x in new['metrics']['jobs']}
        differences = [{'item': j, 'before': old_map[j], 'after': new_map[j]} for j in problem.jobs if old_map[j] != new_map[j]]
    impact: dict[str, Any] = {
        'feasible': True,
        'outcome': 'FEASIBLE',
        'objective_before': old['objective_value'],
        'objective_after': new['objective_value'],
        'delta': delta,
        'direction': 'worsened' if delta > 0 else 'improved' if delta < 0 else 'unchanged',
        'changed_decisions': differences,
    }
    if isinstance(problem, SchedulingProblem):
        old_m = old.get('metrics', {})
        new_m = new.get('metrics', {})
        impact['objective_name'] = old.get('objective_name', 'makespan')
        impact['makespan_before'] = old_m.get('makespan')
        impact['makespan_after'] = new_m.get('makespan')
        impact['total_tardiness_before'] = old_m.get('total_tardiness')
        impact['total_tardiness_after'] = new_m.get('total_tardiness')
        impact['weighted_tardiness_before'] = old_m.get('weighted_tardiness')
        impact['weighted_tardiness_after'] = new_m.get('weighted_tardiness')
        impact['total_setup_before'] = old_m.get('total_setup_time')
        impact['total_setup_after'] = new_m.get('total_setup_time')
        impact['tardy_jobs_before'] = old_m.get('tardy_jobs_count', 0)
        impact['tardy_jobs_after'] = new_m.get('tardy_jobs_count', 0)
        impact['status_before'] = baseline['result'].get('validation_status')
        impact['status_after'] = changed['result'].get('validation_status')
        impact['optimality_before'] = old.get('optimality_status')
        impact['optimality_after'] = new.get('optimality_status')
    return {'baseline': baseline, 'operation': copy.deepcopy(operation),
            'scenario_problem': modified.to_dict(), 'scenario': changed,
            'impact': impact}
