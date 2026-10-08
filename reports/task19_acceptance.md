# Task 19 acceptance evidence

- Start state: `main`, HEAD and `origin/main` and remote `main` all `9f86d0c1fbb56fd5ccda4d6484937a4ea2326e4e`; clean worktree.
- Benchmark command: `python3 -m qit_solver.benchmark --timeout 2 --total 90`. Three sequential repetitions per dataset and solver. See the generated JSON and Markdown reports for every observation.
- Timeout isolation: `tests/test_task19_benchmark.py::test_deadline_kills_worker_and_next_records_continue` passed with a 1 ms deadline; the remaining dataset and solver records were still written.
- Real loopback HTTP: `tests/test_task19_http.py` passed. Small and medium workforce and production CSV imports returned 200; 101 rows and a file over 1 MB returned 422; unsafe Scheduling exact returned 422; the landing page and health route remained available afterward.
- Real Chrome: medium production CSV import with 25 jobs and 5 machines was approved, validated, solved, and rendered 25 Gantt blocks; the comparison control remained enabled and no JavaScript page error was observed. Existing Task 17 and 18 browser tests also passed.
- Full regression: `python3 -m pytest -q --ignore=tests/test_openai_live.py` passed with 432 tests and 19 warnings. The live OpenAI test was excluded as required.

## Observed limits

The built-in exact guard makes all target Scheduling sizes and allocation sizes above 10/5 unsupported for exact comparison. This is a solver safety limit, not an invalid dataset. The local HTTP solver route is synchronous and has no independent server-side execution timeout; its unsafe exact request is rejected promptly, but a general long-running safe request has no product-level timeout message. The benchmark process timeout is isolated to the benchmark worker. At medium production size, the browser remained responsive after the solution completed. No claim about larger UI workloads is made.
