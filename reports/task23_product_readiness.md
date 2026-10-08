# Task 23 — local product readiness

## Supported local product

QIT's current UI handles constrained resource/workforce assignment and parallel machine production scheduling. It supports automatic, bounded exact, and classical heuristic solving. The small allocation quantum simulation is experimental only. Every accepted result is independently validated; the exported browser results were independently replayed in [validator evidence](task23_validator_replay.json). Both families accept strict CSV or XLSX preview and explicit approval before editing. The decision UI provides a baseline, solver comparison, What-If and JSON export.

The supported deployment shape is one loopback Uvicorn worker. The default two active solver slots have no queue and are scoped to that worker. Each request has a 30 second default timeout, configurable up to 120 seconds. Linux `RLIMIT_AS` defaults to 512 MiB per solver process; it does not cap resident memory or the aggregate descendant tree. No cgroup tree cap is installed. Multiple Uvicorn workers would multiply capacity because no global coordinator exists. No performance or quantum advantage claim is made.

## Usability review

| Item | Verdict | Evidence / action |
| --- | --- | --- |
| First use and form meaning | PASS | Workflow cards, four-step page, examples, explicit value/time units and a model preview guide the user; both guided flows completed in Chrome. |
| Required fields and errors | PASS with limitation | Business and production imports report file/row/column and prevent approval. Invalid manual models disable solve and show Turkish status, but the message is not always adjacent to the input. |
| Result meaning and technical codes | PASS | Cost and schedule tables, Gantt, optimality/validator explanation; browser maps solver failures to Turkish actions without showing internal `solver_*` codes. |
| Narrow screen | PASS | 390 px Chrome completed both import/edit/solve flows; tables scroll horizontally. [Workforce](task23_workforce_mobile.png), [production](task23_production_mobile.png). |
| Long operations and recovery | PASS | Validate, solve, compare, import, scenario show working text. Timeout, busy and disconnect retain an enabled retry after error. |

## Boundaries and residual risk

- A single worker has two concurrent solver slots by default. A second worker is outside the supported local topology.
- Address-space limits do not provide a total process-tree memory guarantee. Task 22 found cgroup memory delegation unavailable in this host scope.
- The acceptance data are small, deterministic examples. They show functional readiness, not production scale or a performance guarantee.
- Manual data errors could be placed closer to individual fields in a later UX pass. Current tested errors remain visible, actionable, and do not create false results.
- No live OpenAI, paid API, QPU, system service or deployment was used.
