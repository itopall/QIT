# Task 23 — acceptance decision

## Verdict

**PASS — local product readiness and end-to-end acceptance.** The supported one-worker local app completed both guided Chrome flows, both file formats, decision tools, error/recovery cases, independent validation and offline regression gates. No production deployment or quantum advantage claim was made.

Starting `main` HEAD, local `origin/main`, and remote `main` all matched `a933ad9f8fc84740007de8884a1abf1dccb838e9`; the tree was clean. No reset or rebase was used.

## Gate evidence

| Gate | Result | Evidence |
| --- | --- | --- |
| Clean environment install, first start and health | PASS | [installation smoke](task23_installation_smoke.md); isolated venv, HTTP 200 health/web/first solve |
| Supported single worker and local port | PASS | Launcher fixes `workers=1`, defaults to loopback; missing dependency and port conflict errors tested |
| Workforce guided Chrome acceptance | PASS | HTTP 200 model/solve/compare/scenario; 1625 objective and exported JSON; [browser acceptance](task23_browser_acceptance.md) |
| Production guided Chrome acceptance | PASS | HTTP 200 model/solve/compare/scenario; 9→16 What-If, Gantt and export; [browser acceptance](task23_browser_acceptance.md) |
| CSV and XLSX, bad input, edit after upload | PASS | Both families, four rejection cases each and editable approval flow; [import evidence](task23_import_evidence.json) |
| Exact/heuristic, What-If and comparison | PASS | Explicit method selection in Chrome and both comparison/scenario responses; [browser evidence](task23_browser_evidence.json) |
| Invalid, infeasible, timeout, capacity, disconnect and recovery | PASS | Real HTTP 504 timeout and 503 capacity, browser observations and retries; [error evidence](task23_error_evidence.json) |
| Independent validation and result consistency | PASS | Export replay returned `VALID`/`MATCH` with objective 1625 and 9; [validator replay](task23_validator_replay.json) |
| Usability and product limits | PASS with documented limitation | [product readiness](task23_product_readiness.md), README; manual errors can remain in model/status area rather than beside input |
| Offline regression package and whitespace check | PASS | Test commands and counts below; `git diff --check` clean |

## Tests

The full pytest run explicitly removed `OPENAI_API_KEY` and `QIT_RUN_OPENAI_LIVE`; the optional paid live test was skipped. No paid API was called.

| Command / gate | Result |
| --- | --- |
| `env -u OPENAI_API_KEY -u QIT_RUN_OPENAI_LIVE python3 -m pytest -q` | **442 passed, 1 skipped**, 19 warnings, 89.33 s |
| Task 16–20 targeted workforce, production, import, HTTP and benchmark test modules | **71 passed**, 1 warning, 32.60 s |
| `python3 tests/task21_load.py` | PASS: five load levels, 100/100 sequential 200/VALID, timeout/crash/tree recovery; [Task 23 copy](task23_task21_load_summary.md) and [raw data](task23_task21_load_results.json) |
| `python3 tests/task22_probe.py` | PASS for four simultaneous solver PIDs across two workers; cgroup memory controller remains `PERMISSION_UNAVAILABLE`; [Task 23 copy](task23_task22_multiworker_results.json) |
| Task 23 real Chrome, import, error and validator replay scripts | PASS; linked in [browser acceptance](task23_browser_acceptance.md) |
| `git diff --check` | PASS |

## Changes and limits

Changed README, local launcher/CLI, narrow browser error wording, real Chrome acceptance scripts and evidence reports. Historical `sources/` records were not changed. This is local functional evidence on small examples; it does not prove scale, a total process-tree memory cap, production suitability or quantum advantage. Task 22's cgroup delegation block remains.

Commit and remote SHA are reported in the final Task 23 response after the one allowed commit and push; the report itself is part of that commit.
