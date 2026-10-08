# Task 21 load summary

Environment: Linux-6.8.0-138-generic-x86_64-with-glibc2.35; Python 3.10.12; Running uvicorn 0.52.1 with CPython 3.10.12 on Linux.
Primary server: one Uvicorn worker; max two solver processes; 1.5s deadline; 48.08s campaign.

| Requests | 200 VALID | 503 busy | 504 timeout | Error | Active peak | Median s | Max s | Health | Cleaned |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1 | 1 | 0 | 0 | 0 | 1 | 0.417 | 0.417 | True | True |
| 2 | 2 | 0 | 0 | 0 | 2 | 0.4397 | 0.4506 | True | True |
| 3 | 2 | 1 | 0 | 0 | 2 | 0.4276 | 0.4464 | True | True |
| 5 | 2 | 3 | 0 | 0 | 2 | 0.1001 | 0.4653 | True | True |
| 10 | 2 | 8 | 0 | 0 | 2 | 0.1681 | 0.5019 | True | True |

Sequential: 100 requests; statuses {'200': 100}; all VALID: True; median 0.3476s, max 0.3903s; health True; direct solver children afterward [].
Server parent RSS KiB at 0/25/50/75/100: [126056, 126068, 126072, 126096, 126108]. This samples the Uvicorn process, not child peaks.

Fault results: {'timeout': (504, 200, True), 'crash': (500, 200, True), 'tree': (504, 200, True)}.
cgroup v2: AVAILABLE; {'v2': True, 'memory_controller': True, 'own_cgroup': '/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/snap.code.code-f1402f30-9b8d-42e6-9566-90bd567f9f5a.scope', 'writable_child_cgroup': True, 'status': 'AVAILABLE'}.
Client disconnect: {'started': True, 'pids': [172995], 'cleaned_after_disconnect': True, 'health': True, 'recovery': {'http': 200, 'code': None, 'validation': 'VALID', 'seconds': 0.4002}}.
Concurrent crash isolation: {'barrier_started': True, 'failure': {'http': 500, 'code': 'solver_execution_failed', 'validation': None, 'seconds': 0.0894}, 'other_process_survived': True, 'other_result': {'http': 200, 'code': None, 'validation': 'VALID', 'seconds': 0.461}, 'cleaned': True, 'recovery': {'http': 200, 'code': None, 'validation': 'VALID', 'seconds': 0.3445}}.
Two worker probe: {'503': 4, '200': 4}; marked active 0. Each worker has its own capacity counter.

Raw per-request records and process evidence: `reports/task21_load_results.json`.
