# Task 22 resource feasibility

Reproduction: `python3 tests/task22_probe.py`. Raw timestamps, PID snapshots, `/proc` limits and RSS samples, cgroup reads, request details, and cleanup checks are in [task22_multiworker_results.json](task22_multiworker_results.json). The test uses the fixed `examples/resource_allocation_sample.json` with `exact_reference`, real loopback HTTP, and the Task 21 subprocess barrier fixture. It changes only the launched solver command inside the isolated server. The recorded server command was `/usr/bin/python3 -m uvicorn qit_solver.api:app --host 127.0.0.1 --port 36757 --workers 2 --log-level error`. Per-worker `QIT_HTTP_SOLVER_MAX_ACTIVE=2`; solver timeout 8 seconds.

## Two-worker concurrency — PASS

The recorded Uvicorn parent was PID **200849**; its HTTP workers were **200851** and **200852**. A separate resource-tracker child is excluded from the worker count. At **2026-10-08 19:19:58 UTC**, epoch nanoseconds **1791487198469646412**, four live solver processes were observed before opening the barrier:

| Uvicorn worker PID | Solver PID | Solver PPID | State | RSS KiB | RLIMIT_AS bytes |
|---:|---:|---:|---|---:|---:|
| 200851 | 200920 | 200851 | S | 17968 | 536870912 |
| 200851 | 200924 | 200851 | S | 17968 | 536870912 |
| 200852 | 200918 | 200852 | S | 17928 | 536870912 |
| 200852 | 200923 | 200852 | S | 17988 | 536870912 |

The fifth real HTTP request returned **503 `solver_busy` in 0.0333 s** while the barrier held all four. The barrier was released at epoch nanoseconds **1791487198503875077**, 34.23 ms after the shared snapshot. All first four requests then returned HTTP 200 with `validation_status=VALID`. The four marked solver PIDs disappeared, both workers and the server parent disappeared after shutdown, and a subsequent request returned HTTP 200/VALID. This is direct concurrent process evidence, beyond four successful responses.

## cgroup v2 delegation — BLOCKED / PERMISSION_UNAVAILABLE

Read-only inspection used `/proc/self/mountinfo`, `/proc/self/cgroup`, and the scope's `cgroup.controllers`, `cgroup.subtree_control`, `cgroup.procs`, `memory.max`, `memory.current`, and `memory.events`. The mount is `/sys/fs/cgroup` (`cgroup2`, `rw`, `nsdelegate`, `memory_recursiveprot`). The current user scope is recorded in JSON. Its `cgroup.controllers` is `memory pids`, but its `cgroup.subtree_control` is empty. The scope's `memory.max` was `max`; `memory.current` was **11337089024** bytes at inspection, reflecting other processes in the shared scope. All `memory.events` counters were zero at that instant.

The scope directory and `cgroup.subtree_control` appear writable to this user. A temporary child `qit-task22-200847` could be created, but writing its `memory.max` failed with `PermissionError [Errno 13]`: the memory controller was not enabled for children. The empty parent `cgroup.subtree_control` explains why the child lacks usable memory control despite the controller being advertised at the parent. The temporary child was removed. The scope already contains unrelated processes, so the experiment did not alter controller delegation or move those processes. No sudo or system-wide setting was used.

**Per-request total-tree cgroup memory limiting is not proven or available in this scope.** There is no cgroup `memory.current` sample for the isolated tree, no `memory.max` enforcement result, no new cgroup `memory.events` OOM count, and no cgroup OOM victim observation. These remain Task 23 environment-dependent validation gates.

## Separate RLIMIT_AS tree test — PASS for per-process behavior

A disposable leader PID **200936** spawned child PID **200942** without cgroup migration. Both inherited `RLIMIT_AS=134217728` bytes. The leader allocated 20 MiB and then another 48 MiB while the child held 20 MiB. The maximum sampled combined RSS was **112780 KiB**. Both processes remained under their individual address-space limits; the command exited 0 and both PIDs were gone afterward. The `/proc` samples and line-by-line allocation events are in JSON. RSS is a physical-residency sample and RLIMIT_AS is a virtual-address ceiling, so this does not estimate an exact memory.max threshold. It does demonstrate that one process's RLIMIT_AS does not impose a combined tree cap.

The guarded cgroup test would have used `memory.max=83886080` bytes and `memory.oom.group=1` for only this new test group, but it stopped before launching a process because the controller was unavailable. No OOM was induced, and the host's RAM or swap was not stressed.
