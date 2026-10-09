"""Deterministic decision support over independently validated solver outputs."""
from __future__ import annotations

import copy
import math
from typing import Any

from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.scheduling import SchedulingProblem, ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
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
            jobs = [ScheduledJob(x['job_id'], x['machine_id'], x['start_time'], x['completion_time']) for x in raw]
        except (TypeError, KeyError) as exc:
            raise SolutionValidationError('Malformed schedule') from exc
        report = validate_scheduling_candidate(problem, SchedulingCandidate(jobs, solver, reported_makespan=data.get('objective_value')))
        if report.validation_status != 'VALID':
            raise SolutionValidationError('Result failed independent schedule validation')
        makespan = report.recalculated_objective
        entries = [{'job': x.job_id, 'machine': x.machine_id, 'start': x.start_time,
                    'finish': x.completion_time, 'duration': problem.processing_times[x.job_id][x.machine_id]} for x in jobs]
        machines = []
        for m in problem.machines:
            sequence = sorted((x for x in entries if x['machine'] == m), key=lambda x: (x['start'], x['finish'], x['job']))
            busy = sum(x['duration'] for x in sequence)
            machines.append({'machine': m, 'sequence': sequence, 'busy_time': busy,
                             'idle_time': max(0.0, makespan - busy), 'utilization_percent': _pct(busy, makespan)})
        metrics = {'jobs': entries, 'machines': machines, 'makespan': makespan}
        summary = [f"Çözüm geçerli. Tüm işler {_fmt(makespan)} zaman biriminde tamamlanmaktadır."]
        summary += [f"{m['machine']} kullanım oranı %{_fmt(m['utilization_percent'])}." for m in machines]
        objective_name = 'makespan'
    # A caller supplied candidate can claim OPTIMAL; only the service's completed
    # exhaustive solver metadata is accepted as a proof signal.
    metadata = data.get('metadata') or {}
    proven = solver == 'exact_reference' and data.get('solver_status', 'OPTIMAL') == 'OPTIMAL' and metadata.get('method') in ('exhaustive_enumeration', 'exhaustive_order_and_machine_enumeration')
    if isinstance(problem, SchedulingProblem) and problem.machine_calendars is not None:
        proven = proven and metadata.get('search_complete') is True
    optimality = 'PROVEN_MODEL_OPTIMUM' if proven else 'NOT_PROVEN'
    summary.append('Bu çözüm mevcut matematiksel model için optimaldir.' if proven else 'Geçerli bir çözüm bulundu; global optimum olduğu kanıtlanmamıştır.')
    return {'problem_id': problem.problem_id, 'problem_type': problem.problem_type, 'solver': solver,
            'validation_status': 'VALID', 'objective_name': objective_name,
            'objective_value': report.recalculated_objective, 'optimality_status': optimality,
            'quantum_status': 'EXPERIMENTAL_ONLY' if solver == 'quantum_local' else None,
            'summary': summary, 'metrics': metrics}


def solve_and_analyze(problem: Any, solver_id: str = 'auto') -> dict[str, Any]:
    result = solve(problem, solver_id=solver_id)
    return {'problem': problem.to_dict(), 'result': result.to_dict(), 'analysis': analyze(problem, result)}


def compare_solvers(problem: Any) -> dict[str, Any]:
    # Existing competition plan enforces exact safety and independently validates candidates.
    result = solve(problem, solver_id='compare')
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
    if isinstance(problem, ResourceAllocationProblem) and operation.get('type') == 'capacity':
        resource, capacity = operation.get('resource'), operation.get('capacity')
        if resource not in problem.resources or type(capacity) is not int or capacity < 0:
            raise ProblemValidationError('Scenario capacity must be a non-negative integer for a known resource')
        data['capacities'][resource] = capacity
    elif isinstance(problem, SchedulingProblem) and operation.get('type') == 'machine_unavailable':
        machine = operation.get('machine')
        if machine not in problem.machines:
            raise ProblemValidationError('Scenario machine must be known')
        # Preserve a non-empty machine set; removing the last machine is infeasible.
        if len(problem.machines) == 1:
            return None
        data['machines'].remove(machine)
        if isinstance(problem, SchedulingProblem) and problem.machine_calendars is not None:
            data['machine_calendars'].pop(machine)
        for row in data['processing_times'].values():
            row.pop(machine, None)
        eligibility = {j: [m for m in problem.eligible(j) if m != machine] for j in problem.jobs}
        if any(not value for value in eligibility.values()):
            return None
        data['job_eligibility'] = eligibility
    else:
        raise ProblemValidationError('Unsupported scenario operation')
    return parse_problem_dict(data)


def scenario(problem: Any, operation: dict[str, Any], solver_id: str = 'auto') -> dict[str, Any]:
    baseline = solve_and_analyze(problem, solver_id)
    try:
        modified = scenario_problem(problem, operation)
    except ProblemValidationError as exc:
        if 'Impossible problem' not in str(exc):
            raise
        return {'baseline': baseline, 'operation': copy.deepcopy(operation), 'scenario': None, 'impact': {'feasible': False, 'outcome': 'PROVEN_INFEASIBLE', 'proof': 'structural', 'message': 'Bu senaryoda geçerli çözüm bulunamadı.', 'reason': str(exc)}}
    if modified is None:
        return {'baseline': baseline, 'operation': copy.deepcopy(operation), 'scenario': None, 'impact': {'feasible': False, 'outcome': 'PROVEN_INFEASIBLE', 'proof': 'structural', 'message': 'Bu senaryoda geçerli çözüm bulunamadı.', 'reason': 'En az bir iş için uygun makine kalmadı.'}}
    try:
        changed = solve_and_analyze(modified, solver_id)
    except SolverExecutionError as exc:
        # A scenario with no feasible assignment is a legitimate outcome.
        if not any(token in str(exc) for token in ('NO_FEASIBLE_SCHEDULE', 'HEURISTIC_NO_SCHEDULE', 'No feasible', 'no valid candidate', 'No valid')):
            raise
        outcome = 'PROVEN_INFEASIBLE' if 'NO_FEASIBLE_SCHEDULE' in str(exc) else 'NO_SOLUTION_FOUND'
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
    elif operation['machine'] in changed['problem']['machines']:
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
    return {'baseline': baseline, 'operation': copy.deepcopy(operation),
            'scenario_problem': modified.to_dict(), 'scenario': changed,
            'impact': {'feasible': True, 'outcome': 'FEASIBLE', 'objective_before': old['objective_value'], 'objective_after': new['objective_value'],
                       'delta': delta, 'direction': 'worsened' if delta > 0 else 'improved' if delta < 0 else 'unchanged',
                       'changed_decisions': differences}}
