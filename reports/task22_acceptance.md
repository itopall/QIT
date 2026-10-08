# Task 22 acceptance

## Verdict

- **A. Four simultaneous solvers with two Uvicorn workers: PASS.** Four live, mapped solver PIDs were sampled under one controlled barrier. The fifth real HTTP request returned 503 `solver_busy`.
- **B. Total process-tree memory cap with cgroup v2 in this user scope: BLOCKED / PERMISSION_UNAVAILABLE.** cgroup v2 and `memory` exist, but the current scope does not delegate memory to children; a temporary child's `memory.max` could not be written. No OOM or total-tree enforcement is claimed.
- **Task 22 evidence gate: PASS with the B environment block explicitly recorded.** The unavailable environment feature is not treated as a successful memory guarantee. No production code was modified.

Starting HEAD, local `origin/main`, and remote `main` were all `318d38155f6208746e7c094d5cd8bf9cf710dc41`; the working tree was clean. Branch: `main`.

## Evidence checklist

| Requirement | Result | Evidence |
|---|---|---|
| Two Uvicorn workers | PASS | Parent 200849; worker PIDs 200851 and 200852; `/proc` parent/child records in JSON |
| Four simultaneous solver PIDs | PASS | 200920 and 200924 under 200851; 200918 and 200923 under 200852; same snapshot at 2026-10-08 19:19:58 UTC |
| Fifth real HTTP request | PASS | HTTP 503 `solver_busy`, 0.0333 s, before barrier release |
| cgroup v2 and delegation | BLOCKED / PERMISSION_UNAVAILABLE | cgroup2 mount and memory controller confirmed; empty `cgroup.subtree_control`; child `memory.max` write denied |
| Total-tree memory enforcement and OOM | BLOCKED / NOT PROVEN | No delegated child memory controller; no process was launched into a limited cgroup |
| Process cleanup | PASS | Four solver PIDs, server parent, two workers, RLIMIT leader/child gone; temporary cgroup removed |
| Three architecture choices | PASS | [task22_architecture_decision.md](task22_architecture_decision.md) compares A/B/C on all seven requested dimensions |
| One recommendation | PASS | One Uvicorn worker for the current local MVP, with the memory gap retained |
| Task 16–21 regressions | PASS | Full package includes the relevant HTTP, business, import, Task 19 and Task 20 tests; no production code changed |
| Full test package | PASS | `python3 -m pytest`: **442 passed, 1 skipped, 19 warnings in 88.20 s**; skipped test is optional live OpenAI |

Commands: `git status --short --branch`, `git rev-parse HEAD`, `git rev-parse origin/main`, `git ls-remote origin refs/heads/main`, `python3 tests/task22_probe.py`, `python3 -m pytest`. The probe's exact server command and raw observations are in [task22_multiworker_results.json](task22_multiworker_results.json); interpretation is in [task22_resource_feasibility.md](task22_resource_feasibility.md).

The cgroup block means OOM victim selection, `memory.events` increments, and post-OOM cleanup could not be measured. Task 23 must verify those only on a host with explicit memory-controller delegation. Task 21's single-worker load observations remain the prior baseline; the Task 22 probe does not rerun its 100-request campaign.
