# Task 21 acceptance evidence

## Verdict and environment

`PASS` for the bounded single-worker load and recovery gates. The test ran on Linux 6.8.0-138-generic, Python 3.10.12, Uvicorn 0.52.1, loopback HTTP, one Uvicorn worker, two active solver slots, 1.5 s solver deadline, and a 150 s campaign budget. The completed campaign took 48.08 s. No external service or paid API was used. Exact reference solves used the repository's fixed resource-allocation sample. The controlled failure modes replace only the solver subprocess command; HTTP admission, process launch, process group cleanup, and API error handling remain real.

The reproducible command is `python3 tests/task21_load.py`. Per-request records are in `task21_load_results.json`; the table is in `task21_load_summary.md`. The script asserts the acceptance conditions after writing evidence.

## HTTP load and recovery

| Concurrent requests | HTTP 200 and VALID | HTTP 503 `solver_busy` | 504 | Other | Observed active processes | Median latency s | Maximum latency s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 0 | 0 | 0 | 1 | 0.4170 | 0.4170 |
| 2 | 2 | 0 | 0 | 0 | 2 | 0.4397 | 0.4506 |
| 3 | 2 | 1 | 0 | 0 | 2 | 0.4276 | 0.4464 |
| 5 | 2 | 3 | 0 | 0 | 2 | 0.1001 | 0.4653 |
| 10 | 2 | 8 | 0 | 0 | 2 | 0.1681 | 0.5019 |

All five scenarios retained a responsive `/health`, cleaned their marked solver processes, and accepted a subsequent 200/VALID solve. A 504 `solver_timeout` was followed by 200/VALID. A worker exit 7 returned 500 `solver_execution_failed`, then 200/VALID. An invalid problem returned 400 `INVALID_PROBLEM`, then 200/VALID. During a concurrent crash, a separate admitted solver stayed running and returned 200/VALID; the crash request did not terminate it.

The 100 sequential requests returned 100 HTTP 200/VALID responses. Their median latency was 0.3476 s and maximum 0.3903 s; `/health` plus a further solve succeeded afterward. Uvicorn parent RSS at request 0/25/50/75/100 was 126056/126068/126072/126096/126108 KiB, a 52 KiB increase. This short run shows no material growth; it does not establish a long-term memory-leak bound. No direct solver child remained under Uvicorn after the 100th request. All marked solver leaders were reaped after each load case. A forced timeout with a child and grandchild also left all three PIDs gone. A disconnected client caused prompt cleanup and the next request returned 200/VALID.

## Resource governance and multi-worker limit

`SolverCapacity.active` is a module-level counter protected by a thread lock in `qit_solver/http_execution.py`. It is local to each Uvicorn worker. Admission returns 503 immediately when two slots are occupied; it has no queue. The execution deadline starts at subprocess launch and includes serialization and independent validation. A timeout sends SIGTERM to the request's process group, waits 0.3 s, then sends SIGKILL and waits for the leader. Cleanup precedes slot release. Client disconnect monitoring was added in this task because a live closed socket previously left its solver running until normal completion or timeout.

The Linux 512 MiB `RLIMIT_AS` is set before exec. During the three-generation timeout test, leader, child, and grandchild each showed 536870912 bytes in `/proc/<pid>/limits`, with RSS samples of 17956, 17824, and 5248 KiB respectively. Inheritance is confirmed. `RLIMIT_AS` limits each process's virtual address space; it does **not** cap the combined process tree's memory. Multiple solver processes and multiple Uvicorn workers can therefore consume more than 512 MiB in total. No cgroup limit is installed by this task.

cgroup v2 and its memory controller are present. The current delegated scope and `cgroup.subtree_control` indicate write permission, so cgroup v2 is `AVAILABLE` for a future per-request tree limit. The scope's `memory.max` is `max`. No cgroup was created and no privileged or system-wide change was made. Actual delegation and process migration still need validation before production use.

A controlled two-worker loopback probe sent eight requests and returned four 200/VALID and four 503; `/health` responded. The probe did not capture concurrent child PIDs, so it is response evidence, not direct proof of four simultaneous solver processes. Static inspection proves each worker loads an independent module-level counter and can admit two, so a global limit of two is absent and four concurrent processes are possible. The 512 MiB address-space limit is also applied independently to each worker's spawned solver process; there is no shared worker-level or global memory budget.

## Regression and remaining risks

Task 16–20 targeted regressions: `118 passed` in 44.80 s, including Task 19 and Task 20 process and live HTTP acceptance. Full `tests/`: `358 passed, 1 skipped` in 67.25 s. The optional live OpenAI test was skipped; no paid API was called.

The live multi-worker probe did not directly sample peak solver process count. The observed parent RSS trend covers 100 short requests, not prolonged operation or peak child RSS. Writable cgroup permission was inspected but no cgroup memory limit was exercised. Recommended next work: add a measured cgroup v2 per-request tree budget if deployment needs a total-memory guarantee, and use a supervised multi-worker test that samples child PIDs at a fixed barrier.
