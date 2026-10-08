"""Recheck exported browser results with the independent validators."""
from __future__ import annotations

import json
from pathlib import Path

from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ROOT = Path(__file__).resolve().parents[1]
reports = {}
for family in ('workforce', 'production'):
    packet = json.loads((ROOT / f'reports/task23_{family}_export.json').read_text())
    problem, result = parse_problem_dict(packet['problem']), packet['result']
    if family == 'workforce':
        report = validate_candidate_solution(problem, CandidateAssignment(result['assignment'], solver_reported_objective=result['objective_value']))
    else:
        candidate = SchedulingCandidate([ScheduledJob(**job) for job in result['solution']], result['selected_solver'], reported_makespan=result['objective_value'])
        report = validate_scheduling_candidate(problem, candidate)
    reports[family] = report.to_dict()
    assert reports[family]['validation_status'] == 'VALID'
    assert reports[family]['objective_integrity_status'] == 'MATCH'
    assert reports[family]['recalculated_objective'] == result['objective_value']
(ROOT / 'reports/task23_validator_replay.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(reports, ensure_ascii=False, indent=2))
