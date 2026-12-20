# QIT Solver MVP

Yerel pilot sürüm adayı: **v0.1.0**. [Türkçe kullanıcı kılavuzu](docs/user_guide_tr.md), [sürüm notları](docs/release_notes_v0.1.0.md) ve [pilot kullanım kontrol listesi](docs/pilot_checklist_tr.md). Sürüm kimliğini `python -m qit_solver --version` veya `python scripts/start_local.py --version` ile kontrol edin; HTTP API yolu `/v1` olarak kalır.

### Proje Hafızası ve Dokümantasyon Giriş Noktaları
Projede çalışan yapay zekâ ajanları (Claude, Antigravity, Codex) ve mühendisler için tek kanonik hafıza hiyerarşisi:
- **[PROJECT_INSTRUCTIONS.md](PROJECT_INSTRUCTIONS.md)**: Ajan rolleri, çalışma kuralları, korunan ağaç ve iş akışı ilkeleri.
- **[PROJECT_STATE.md](PROJECT_STATE.md)**: Kanonik çapraz-workstream güncel gerçek durumu, S1/S2/S3 merge SHA'ları, test kanıtları ve sistem limitleri.
- **[SESSION_HANDOFF.md](SESSION_HANDOFF.md)**: Aktif görev, oturum devir bağlamı ve sıradaki somut adımlar.
- **[AGENTS.md](AGENTS.md)**: Model-bağımsız ajan okuma hiyerarşisi, Proje Pusulası kuralları ve referans seçim protokolü.
- **[PROJECT_STATUS.md](PROJECT_STATUS.md)**: Proje Pusulası yalın panel durumu.
- **[docs/technical_references.md](docs/technical_references.md)**: Kuantum ve hibrit optimizasyon Ar-Ge araştırmaları için onaylanmış 6 harici referans rehberi (görev odaklı seçici inceleme).


## Yerel kullanım ve ürün sınırları

Linux üzerinde Python 3.10+ ile izole kurulum:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/start_local.py --port 8000
```

`http://127.0.0.1:8000/` arayüzünü açın; `GET /health` sunucunun ayakta olduğunu denetler. `--port` yerel portu değiştirir. Başlatma varsayılan olarak yalnızca `127.0.0.1` adresine bağlanır ve **tek Uvicorn worker** çalıştırır. Port kullanımda veya bağımlılık eksikse başlatıcı anlaşılır hata verir. Ctrl+C sunucuyu kapatır. Sistem servisi veya dağıtım gerekmez.

Arayüz iki problem ailesini destekler: kapasite ve uygunluk kısıtlı **iş gücü/kaynak atama** ile paralel makinelerde **üretim çizelgeleme**. Otomatik seçim, güvenlik sınırı içindeki kesin çözüm ve klasik sezgisel çözüm kullanılabilir. Yerel kuantum simülasyonu yalnızca küçük kaynak atama modellerinde deneysel seçenektir; varsayılan üretim çözümü veya kanıtlanmış avantaj değildir. Her gösterilen çözüm bağımsız validator tarafından denetlenir. İki ailede CSV ve XLSX içe aktarma, dosya sonrası form düzenleme, What-If, kesin/sezgisel karşılaştırması ve doğrulanmış temel sonucun JSON dışa aktarımı vardır.

Yerel HTTP çözücü aynı anda varsayılan olarak en fazla iki solver süreci çalıştırır; doluysa istek bağlantı açıkken sırada bekler (örnek başına en çok 5 bekleyen, en çok 60 saniye; #408). Sıra doluysa veya bekleme süresi dolarsa 503 `solver_busy` döner. Kimlik modu açıkken (`QIT_IDENTITY_MODE=proxy`) kullanıcı başına aynı anda en çok bir çözüm çalışır; ikinci istek 409 `solve_in_progress` alır. İstek başına varsayılan süre sınırı 30 saniye; yapılandırmayla en çok 40 saniyeye çıkarılabilir (#412). Linux `RLIMIT_AS` varsayılan 512 MiB sanal adres alanını **her solver sürecine ayrı ayrı** uygular; birleşik süreç ağacı veya gerçek bellek kullanımını sınırlamaz. cgroup bellek denetimi kurulmamıştır. Çok worker, süreç başına kapasiteyi çoğaltır; küresel kapasite koordinatörü yoktur. Bu nedenle desteklenen yerel kullanım tek worker ile sınırlıdır. Kontrollü pilot dağıtımı (`deploy/pilot/`) süreç arızasına karşı her biri tek worker'lı iki ayrı örnek çalıştırır; eşzamanlılık ve oturumlar örnek başınadır, nginx her kullanıcıyı bir örneğe bağlar (K1, #361). Ölçeklenebilirlik, performans üstünlüğü ve quantum avantajı iddia edilmez.

## HTTP solver execution safety (Task 20)

Every HTTP route that starts optimization (`/v1/solve`, `/v1/solve-intake`,
`/v1/solve-draft`, `/v1/decision/solve`, `/v1/decision/compare`, and
`/v1/decision/scenario`) validates input first, then runs the existing solver
and independent validator in a fresh Linux process. A What-If request includes
both baseline and changed solves within one process and one budget. Model,
import, interpretation, health, and capability routes do not start solvers.
The benchmark remains a separate offline process-isolated measurement tool.

The default wall-clock budget is 30 seconds, measured from subprocess launch
through result serialization and validation. `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`
sets it up to `QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS` (default and hard ceiling:
40 seconds, #412). Clients cannot request a larger budget. The Linux child process
has a 1 GiB `RLIMIT_AS` address-space limit by default (512 MiB before #448; two-thread CP-SAT peaks at ~605 MiB), configured with
`QIT_HTTP_SOLVER_MEMORY_MB` (minimum 128). Failure to apply isolation fails
the request. Timeouts and cancellations terminate the entire process group,
first with SIGTERM and then SIGKILL after a short grace period. A process that
exits without a verified result cannot produce a `VALID` response.
Linux `RLIMIT_AS` limits virtual address space, not resident memory or the
combined memory of descendants. A worker-reported `MemoryError` or explicit
mapping failure is treated as resource exhaustion. A bare SIGKILL, SIGSEGV,
or failed process launch does not prove that the address-space limit was hit
and is reported as a solver execution failure. Supervisor-initiated deadline
termination is always reported as `TIMEOUT`.

`QIT_HTTP_SOLVER_MAX_ACTIVE` limits active solver processes to 2 by default.
When full, a solve request waits in a FIFO queue while its connection stays
open (#408): at most `QIT_HTTP_SOLVER_QUEUE_MAX` waiters (default 5, 0 disables
the queue) for at most `QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS` (default 60, max 75).
A full queue or an expired wait returns HTTP 503 `solver_busy` with
`Retry-After` and `details.reason` `queue_full` or `queue_timeout`. A client
that disconnects leaves the queue. With `QIT_IDENTITY_MODE=proxy`, each user may
have one solve running or queued; a second one returns HTTP 409
`solve_in_progress` without entering the queue. Imports and `/v1/interpret`
do not queue. These limits are per Uvicorn worker process. Multiple Uvicorn workers
multiply the possible total because there is no global coordinator.
Live queue position (#467): a solve request may carry `X-QIT-Queue-Token`
(32–64 characters `[A-Za-z0-9_-]`, generated by the client); while it waits,
`GET /v1/solver/queue/{token}` returns `{"state": "queued", "position": n,
"queued_ahead": n-1}` and, once it holds a solver slot, `{"state": "running"}`.
Unknown, finished, malformed or another user's tokens all return the same 404
`queue_token_not_found`. The position is per instance; nginx
`hash $remote_user consistent` keeps a user's polls on the instance that holds
the request. A malformed token never rejects the solve itself.
Solver failures use `{ "error": { "code": "...", "message": "Türkçe mesaj",
"details": {} } }`: `solver_timeout` (504), `solver_resource_limit`
(507), `solver_busy` (503), `solve_in_progress` (409), `solver_execution_failed` (500), and
`solver_validation_failed` (422). When `/v1/decision/compare` (or `solver:
"compare"`) produces no candidate that passes independent validation and no
solver proved infeasibility, the response is `NO_VALID_CANDIDATE` (422) instead
of a 500. Existing successful response bodies stay
unchanged. Error details mark completed failure classes as `TIMEOUT`,
`RESOURCE_LIMIT`, `SOLVER_ERROR`, or `VALIDATION_FAILED`. Unsupported quantum
requests remain rejected by capability checks.

CP-SAT warm-start fallback (#430): CP-SAT scheduling builds a complete
operation-level EDD/SPT warm-start plan and gives it to the model as a hint.
If CP-SAT returns no solution within its own `time_limit`, raises `MemoryError`,
or is skipped because the model's estimated peak address space exceeds 85% of
the process `RLIMIT_AS` (size guard), and that plan is complete, the response is
HTTP 200 with the plan instead of an error. The worker revalidates the plan
like any result. Such a response carries `metadata.solution_source`
`WARM_START_PLAN` (otherwise `CP_SAT_SEARCH`), `metadata.warm_start_fallback_reason`
(`CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`, `CP_SAT_MEMORY_ERROR` or `MODEL_SIZE_LIMIT`)
and `metadata.model_size_check` (estimated peak, limit and budget in MiB, when
the guard ran), with status `FEASIBLE`, `is_optimal` false and
`best_objective_bound` and `optimality_gap` `null`. `solver_timeout` (504) now
returns for CP-SAT only when the supervisor's wall-clock budget expires, or when
CP-SAT finds no solution and no complete plan exists. Model and plan
construction run outside CP-SAT's `time_limit`, so on a large model the total
time can exceed `time_limit`; when it exceeds the supervisor budget
(`QIT_HTTP_SOLVER_TIMEOUT_SECONDS`), the plan is lost too and the request
returns 504.

## Performance benchmark (Task 19)

Run the offline, sequential benchmark with `python3 -m qit_solver.benchmark --timeout 2 --total 90 --memory-mb 768 --repeats 3`. It writes `reports/task19_benchmark.json` and `reports/task19_benchmark.md`. The dataset seed defaults to `20261008`; allocation sizes are 10/5, 25/10, 50/20, 100/30 tasks/resources and scheduling sizes are 10/3, 25/5, 50/10, 100/15 jobs/machines. Each allocation task has two eligible workers and costs drawn uniformly as integers from 10 to 100. Capacities cover a validated round-robin witness plus one spare slot per worker. Scheduling jobs have two eligible machines, durations drawn uniformly as integers from 1 to 24, and release times cycling from 0 to 6. A separate allocation dataset is canonically valid but infeasible because all ten tasks require one worker with capacity one. Valid scheduling instances with positive finite durations and nonempty eligibility are always schedulable.

To benchmark one user-supplied instance instead, pass `--problem`: `python3 -m qit_solver.benchmark --problem examples/resource_allocation_sample.json --solvers exact_reference,classical_heuristic,quantum_local --repeats 3 --output benchmark_result.json`. `--solvers` defaults to `exact_reference,classical_heuristic` and is only accepted with `--problem`; `--seed` is passed to `quantum_local`. Each run uses the same isolated, memory-limited worker and independent validation as the default benchmark. Records report the instance SHA-256, solver, objective, feasibility, runtime, seed, status/reason and an evidence class (`VALIDATED_PROVEN_OPTIMAL`, `VALIDATED_FEASIBLE_HEURISTIC`, `VALIDATED_FEASIBLE_LOCAL_SIMULATOR` or `NO_VALID_SOLUTION`); unsupported solvers are recorded as `UNSUPPORTED`. Malformed problem JSON and unknown solver ids exit with status 2 and write nothing. An `--output` ending in `.json` is the result file; otherwise `external_benchmark.json` is written in that directory.

Repeat `--problem` to benchmark a comparison set: every instance is validated before any solver runs, budgets apply per instance, and a combined JSON (default `external_benchmark_set.json`) plus a Markdown table with the same stem are written. Records also carry task and logical-variable counts, and inside the exact enumeration bound a validator-based feasible-assignment count. `reports/mvp03/` holds the MVP-03 instance set (existing examples, quality fixtures and generated datasets with seed `20261008`) and its results.

Add `--lower-bound` (only with `--problem`) to compute, in the same isolated, memory-limited worker and per-run timeout, an LP-relaxation lower bound for resource allocation (`qit_solver/lower_bound.py`, SciPy HiGHS, which Qiskit already requires). The LP keeps eligibility, capacities and DROP costs; its capacity duals are turned into a Lagrangian weak-duality bound recomputed in exact rational arithmetic, so the reported `lower_bound` is valid even if the LP solve is imprecise. Summary rows then carry `lower_bound`, `lower_bound_method`, `bound_status` (`CERTIFIED`, `CERTIFIED_WEAKER_THAN_LP`, `LP_INFEASIBLE`, `LP_UNBOUNDED`, `TIMEOUT`, `NUMERICAL_ERROR`, `UNSUPPORTED`, `ERROR`, or `CONTRADICTED` when a validated objective falls below it), `gap_to_lower_bound` and `gap_percent` (only for a positive bound). Without a certified bound no gap is produced, and the bound is never reported as an exact optimum. `reports/mvp04/` holds the MVP-03 instance set rerun with bounds.

Each solver repetition runs in a fresh child process. The worker reports wall time and CPU time around the existing solver service and independent validation, plus process peak RSS; the parent separately records end-to-end process wall time. The Linux address-space limit (`RLIMIT_AS`) is enforced before the worker starts. BLAS thread counts are fixed to one so numerical library startup fits that limit. Timeouts terminate the process group, record `TIMEOUT`, and allow later repetitions to proceed; CPU/RSS for killed workers are unavailable. The total budget prevents unbounded campaigns. Exact execution stays behind the existing 50,000-space safety bound, with larger cases recorded as `UNSUPPORTED`. Quantum simulation is excluded by default. Objective gaps appear only after a completed, independently validated exact optimum. Dataset hashes, platform, Python version, every repetition, and repeat-output consistency are in the JSON report.

QIT Solver supports two problem families through `solve(problem)` and the same CLI entry point.

## Supported Problem Families

```text
QIT
├── Resource Allocation
│   ├── exact
│   ├── classical
│   └── experimental quantum
└── Parallel Machine Scheduling
    ├── exact
    ├── classical
    └── cp_sat (Google OR-Tools)
```

Scheduling JSON uses `problem_type: "parallel_machine_scheduling"`, nonempty unique `jobs` and `machines`, and `processing_times[job][machine]` with finite positive durations. Optional `job_eligibility[job]` lists eligible machines; optional `release_times[job]` and `due_dates[job]` are finite nonnegative numbers. Every job runs on an eligible machine after its release time. Jobs or operations on the same machine cannot overlap.

Supported Scheduling objectives:
- `min_makespan`: Minimum maximum completion time ($\max C_j$).
- `min_total_tardiness`: Minimum total tardiness ($\sum \max(0, C_j - d_j)$).
- `min_weighted_tardiness`: Minimum priority-weighted tardiness ($\sum w_j \max(0, C_j - d_j)$) using `priority_weights`.
- `min_tardy_jobs` (aliases `tardy_jobs`, `min_late_jobs`): Minimum number of tardy jobs ($\sum [C_j > d_j]$), lexicographically followed by minimum total tardiness among plans with that count. Every job needs a due date (fail-closed). The exact solver enumerates both stages, so its proof covers both. CP-SAT solves two stages within one `time_limit`: `proven_optimality_status` and `best_objective_bound` refer to the tardy-job count only, and the result metadata states the tie-breaker separately (`tie_breaker_status`: `PROVEN_OPTIMAL`, `FEASIBLE`, `NOT_IMPROVED_TIME_LIMIT` or `NOT_RUN_TIME_LIMIT`; `proven_optimality_scope`: `tardy_jobs_count_and_total_tardiness`, `tardy_jobs_count_only` or `none`). Weighted tardy-job count and Adaptive LNS are not supported.

Advanced Scheduling capabilities (Milestone P3 & P4):
- **Multi-Operation Routing (P3/S3):** Linear and branching job routes (`operations`, `dependencies`/`precedences`, `routes`) with strict DAG cycle detection.
- **Sequence-Dependent Setup & Changeover Times (P3/S4):** Machine and family-based transition matrices (`setup_times`, `setup_families`, `initial_setup_times`) modeled via CP-SAT `AddCircuit`.
- **Calendar & Planned Maintenance (P3/S1–S5):** Machine work windows (`available`), maintenance windows (`maintenance_windows`), and planning horizon enforcement.
- **Interactive Gantt & What-If Comparison (P3/S5):** Web UI features rich visual Gantt charts (setup blocks, maintenance windows, tardiness borders, tooltips, legend) and a 6-type What-If comparison engine (`machine_unavailable`, `maintenance_window`, `due_date`, `priority_weight`, `duration`, `setup_time`) with guaranteed baseline immutability.
- **Synthetic Manufacturing Scenarios & Operator UAT (P4/S1):** Standardized deterministic synthetic scenario library (`fixtures/manufacturing_scenarios/`, `qit_solver.manufacturing_scenarios`) covering shift/maintenance calendars, multi-operation routings, asymmetric setups, and weighted tardiness; accompanied by an operator user acceptance test guide ([`docs/OPERATOR_UAT_GUIDE.md`](docs/OPERATOR_UAT_GUIDE.md)) with explicit `NOT_RUN` checklist for field deployment. Real customer or live factory data is never used.
- **CP-SAT Scale, Performance & Oracle Benchmarks (P4/S2):** Offline, reproducible benchmark harness (`qit_solver/scale_benchmark.py`, `scripts/run_p4_s2_scale_benchmarks.py`) testing scalability, solution quality, CPU and peak RSS memory across small, medium, large, infeasible, and invalid tiers under 3 seeds and 2 timeout profiles (`tight` 0.5s, `standard` 5.0s). Small instances are cross-validated against the independent exact reference oracle (`solve_scheduling_exact`) with 100% match on supported cases and explicit `NOT_SUPPORTED` for multi-operation DAGs. Minimization optimality gaps ($\Delta = Z - B$) are measured without fabrication (`NOT_AVAILABLE` when bounds are absent), and strict `FEASIBLE ≠ OPTIMAL` anti-elevation rules prevent unproven solutions from being certified as optimal. Raw JSON and CSV evidence is preserved in `reports/p4_s2_scale_benchmark.json`, `reports/p4_s2_scale_benchmark.csv`, and summarized in `reports/p4_s2_scale_benchmark.md`.

```bash
python3 -m qit_solver solve examples/parallel_machine_scheduling_sample.json --objective min_makespan
```

`--solver auto` selects exact enumeration for small instances, OR-Tools CP-SAT (`cp_sat`) or a deterministic heuristic for larger scheduling instances. `--solver compare` runs multi-solver comparison with independent validation. `quantum_local` supports Resource Allocation only; its Task 5 status remains `EXPERIMENTAL_ONLY` (no quantum advantage claimed).

## Architecture

```text
Solver adapters
        ↓
Candidate pool
        ↓
Independent validation
        ↓
Best valid solution
```

The `qit_solver` package separates:

1. **Problem Model & Parsing (`qit_solver.model`)**: Canonical dataclasses, JSON loaders, validation against malformed, duplicate, or contradictory definitions.
2. **Solver Adapters (`qit_solver.adapter`)**: Minimal explicit adapter contract (`SolverAdapter`) wrapping concrete solver implementations (`ExactReferenceAdapter`, `ClassicalHeuristicAdapter`). Adapters provide stable solver IDs, capability checks, and structured execution metadata.
3. **Solver Registry (`qit_solver.registry`)**: Explicit, deterministic registry resolving supported solvers without runtime module discovery or dynamic plugins.
4. **Execution Plan (`qit_solver.execution_plan`)**: Separates solver selection from solver execution. Generates structured plans for single-solver modes (`auto`, `exact_reference`, `classical_heuristic`) and multi-solver competition (`compare`), enforcing search-space thresholds and exact safety guards.
5. **Candidate Pool & Competition (`qit_solver.competition`)**: Manages candidate pools with immutable solver provenance. Deterministically selects the winning candidate strictly by the **lowest independently recalculated objective** among accepted feasible candidates (never ranking by solver-reported objectives). Breaks ties deterministically via explicit solver priority and sorted assignment representation.
6. **Candidate & Independent Validator (`qit_solver.validator`)**: Independent solution evaluator that recalculates objective values, enforces capacities, checks structural completeness and eligibility, without trusting solver-reported objectives. All solvers pass through this identical independent validation boundary.
7. **Exact Reference Solver (`qit_solver.exact_reference`)**: Exhaustive classical solver with deterministic lexicographical tie-breaking for small reference instances where guaranteed global optimum is safe to compute.
8. **Classical Heuristic Solver (`qit_solver.classical_heuristic`)**: Scalable classical solver employing deterministic multi-start local search with bounded evaluation budgets, adaptive penalties, 1-opt local moves, and 2-opt swaps. Operates completely independently of the exact optimum.
9. **Deterministic Solver Selector (`qit_solver.selector`)**: Explainable selection policy computing safe search-space estimates `product(len(eligible_options_for_task))`. Small instances (below threshold) route to `exact_reference`; larger instances route to `classical_heuristic`.
10. **Service & Orchestration (`qit_solver.service`)**: High-level `solve()` and `solve_competition()` APIs with automatic solver selection (`solver_id="auto"`), multi-solver comparison (`solver_id="compare"`), failure isolation across solvers, exact safety guards preventing accidental massive enumeration, and mandatory independent validation.
11. **Command-Line Interface (`qit_solver.cli`)**: CLI tool supporting auto selection, explicit overrides (`--solver`), multi-solver comparison (`--solver compare`), safety threshold tuning, and deliberate opt-in for exact enumeration (`--allow-unsafe-exact`).

## Quickstart

Install the runtime dependencies with `python3 -m pip install -r requirements.txt`
before using the Python service, CLI, or local HTTP API. The experimental
`quantum_local` path uses the local Qiskit Aer simulator; no cloud credentials
are needed. To run the repository tests, install `pytest` separately.

### Running via CLI

Solve a problem JSON file using default automatic selection:

```bash
python3 -m qit_solver solve examples/resource_allocation_sample.json
```

Run multi-solver comparison mode:

```bash
python3 -m qit_solver solve examples/resource_allocation_sample.json --solver compare
```

Explicitly override solver selection:

```bash
# Force classical heuristic
python3 -m qit_solver solve examples/resource_allocation_sample.json --solver classical_heuristic

# Force exact reference solver
python3 -m qit_solver solve examples/resource_allocation_sample.json --solver exact_reference
```

If an instance exceeds the exact solver safety guard (default 50,000 combinations), accidental exhaustive enumeration is blocked. In `compare` mode on large instances, unsafe exact enumeration is safely skipped by default with an explicit skip reason. To force execution:

```bash
python3 -m qit_solver solve large_problem.json --solver exact_reference --allow-unsafe-exact
```

Output is emitted to `stdout` as structured JSON. In `compare` mode, output includes the execution plan, candidate pool diagnostics, and winner:

```json
{
  "problem_id": "example_resource_allocation_01",
  "problem_type": "constrained_resource_allocation",
  "requested_mode": "compare",
  "execution_plan": {
    "requested_mode": "compare",
    "solvers_to_execute": [
      "exact_reference",
      "classical_heuristic"
    ],
    "skipped_solvers": {},
    "reason": "Comparison mode executing both exact_reference and classical_heuristic within safety guard (36 <= 50000).",
    "estimated_exact_search_space": 36,
    "selection_threshold": 10000,
    "safety_guard": 50000,
    "allow_unsafe_exact": false
  },
  "candidate_count": 2,
  "accepted_candidate_count": 2,
  "rejected_candidate_count": 0,
  "skipped_solver_count": 0,
  "execution_failure_count": 0,
  "winner_solver": "exact_reference",
  "winner_assignment": {
    "TaskA": "Worker1",
    "TaskB": "Worker1",
    "TaskC": "Worker2",
    "TaskD": "DROP"
  },
  "winner_recalculated_objective": 14.0,
  "winner_validation_status": "VALID",
  "candidates": [
    {
      "solver_id": "exact_reference",
      "solver_status": "OPTIMAL",
      "assignment": {
        "TaskA": "Worker1",
        "TaskB": "Worker1",
        "TaskC": "Worker2",
        "TaskD": "DROP"
      },
      "solver_reported_objective": 14.0,
      "recalculated_objective": 14.0,
      "objective_integrity_status": "MATCH",
      "is_accepted": true,
      "rejection_reason": null,
      "is_execution_failure": false,
      "execution_error": null,
      "solver_metadata": {
        "method": "exhaustive_enumeration",
        "tie_breaking": "lexicographical_ascending"
      },
      "validation_report": {
        "is_structurally_valid": true,
        "is_feasible": true,
        "recalculated_objective": 14.0,
        "resource_usage": {
          "Worker1": 2,
          "Worker2": 1
        },
        "capacity_violations": {
          "Worker1": 0,
          "Worker2": 0
        },
        "total_capacity_violations": 0,
        "validation_status": "VALID",
        "objective_integrity_status": "MATCH",
        "is_objective_consistent": true,
        "error_messages": []
      }
    },
    {
      "solver_id": "classical_heuristic",
      "solver_status": "SUCCESS",
      "assignment": {
        "TaskA": "Worker1",
        "TaskB": "Worker1",
        "TaskC": "Worker2",
        "TaskD": "DROP"
      },
      "solver_reported_objective": 14.0,
      "recalculated_objective": 14.0,
      "objective_integrity_status": "MATCH",
      "is_accepted": true,
      "rejection_reason": null,
      "is_execution_failure": false,
      "execution_error": null,
      "solver_metadata": {
        "method": "deterministic_multi_start_local_search",
        "starts_executed": 5,
        "moves_accepted": 0,
        "evaluations_performed": 29,
        "termination_reason": "budget_exhausted_or_local_optima_reached"
      },
      "validation_report": {
        "is_structurally_valid": true,
        "is_feasible": true,
        "recalculated_objective": 14.0,
        "resource_usage": {
          "Worker1": 2,
          "Worker2": 1
        },
        "capacity_violations": {
          "Worker1": 0,
          "Worker2": 0
        },
        "total_capacity_violations": 0,
        "validation_status": "VALID",
        "objective_integrity_status": "MATCH",
        "is_objective_consistent": true,
        "error_messages": []
      }
    }
  ],
  "diagnostics": {
    "execution_notes": []
  }
}
```

### Python API Usage

```python
from qit_solver import load_problem_from_file, solve, solve_competition

problem = load_problem_from_file("examples/resource_allocation_sample.json")

# Default: automatic solver selection and independent validation
result = solve(problem)

print("Selected solver:", result.metadata["selected_solver"])
print("Feasible:", result.is_feasible)
print("Objective:", result.recalculated_objective)
print("Assignment:", result.assignment)

# Multi-solver competition mode
competition = solve_competition(problem)
print("Winner solver:", competition.winner_solver)
print("Winner recalculated objective:", competition.winner_recalculated_objective)

# Quantum candidate path
quantum_result = solve(problem, solver_id="quantum_local")
print("Quantum solver status:", quantum_result.solver_status)
print("Quantum recalculated objective:", quantum_result.recalculated_objective)

# Quantum-inclusive competition
quantum_competition = solve_competition(problem, include_quantum=True)
print("Winner with quantum included:", quantum_competition.winner_solver)
```

## Local Quantum Candidate Pipeline

```text
Resource Allocation Problem
        ↓
Quantum-compatible encoding (binary one-hot)
        ↓
Local quantum/simulator execution (AerSimulator)
        ↓
Sampling
        ↓
Canonical assignment decoding
        ↓
CandidateAssignment
        ↓
Existing independent validator
        ↓
Candidate competition
```

The quantum pipeline operates under the standard `SolverAdapter` contract (`QuantumLocalAdapter`, solver ID `quantum_local`).
It participates in multi-solver competition on equal terms with classical solvers, with no trust advantage or tie priority.
The local quantum candidate pipeline is bounded to safe problem sizes (default capability limit: 16 logical qubits) and runs locally via Qiskit Aer simulation.

> **Note on scientific claims**: `quantum_local` is a candidate solver path in the product multi-solver architecture; it is not evidence of quantum advantage, speedup, or physical QPU superiority.

To run explicit quantum solving or quantum-inclusive comparison via CLI:

```bash
# Explicit quantum candidate
python3 -m qit_solver solve problem.json --solver quantum_local

# Quantum-inclusive competition
python3 -m qit_solver solve problem.json --solver compare --include-quantum
```

### Local QAOA quality gate

`quantum_local` defaults to fixed depth-1 QAOA (`gamma=0.2`, `beta=0.4`). Explicitly select a bounded deterministic Cartesian grid search:

```bash
python3 -m qit_solver solve problem.json --solver quantum_local \
  --quantum-strategy parameter_search --gamma-grid 0.2 0.7 --beta-grid 0.4 0.8 \
  --quantum-shots 128 --quantum-seed 20261005
python3 -m qit_solver.quantum_quality > quantum_quality.json
```

The grid uses one seeded AerSimulator execution per parameter pair. Defaults are at most 16 evaluations, 16,384 total requested shots, and 16 logical qubits. `--max-parameter-evaluations` and `--max-total-shots` can tighten these limits. The solver validates every decoded sampled assignment independently and selects the lowest recalculated feasible objective. Metadata includes the full per-configuration sample counts, failed configurations, selected parameters, shot accounting, structural and feasibility rates, and candidate provenance. A failed execution records zero sampled shots and its requested budget separately. Identical results require the same simulator version and environment as well as the same problem, grid, shots, and seed.

The benchmark runs fixed and searched QAOA before calling the exact reference and existing classical heuristic adapters. It reports optimum-hit probability and optimality gap only in evaluation, after candidate generation. The searched run uses more total shots than fixed, so the comparison measures quality under stated budgets rather than equal-cost performance. The decision gate can return `PROMISING_FOR_HARDWARE_EXPERIMENT`, `EXPERIMENTAL_ONLY`, or `REWORK_REQUIRED`; these are local simulator quality judgments, not claims of quantum advantage or hardware readiness. Ordinary `auto` solving remains unchanged.

The current gate requires complete searched-solver validity, at least 87.5% fixture optimum hits, no worse mean objective gap than the classical adapter, at least one fixed-to-search objective improvement, and no regression before returning `PROMISING_FOR_HARDWARE_EXPERIMENT`. Weak or unchanged quality returns `EXPERIMENTAL_ONLY`; simulator execution failures return `REWORK_REQUIRED`. The checked-in [quality report](reports/quantum_quality.json) records every fixture and the aggregate decision.

## Running Tests

```bash
python3 -m pytest tests/
```

For the full repository regression suite, including historical research tests
under `sources/`, run `python3 -m pytest`.

## Structured intake (Task 7)

```text
External structured data
        ↓
QIT Intake
        ↓
Canonical optimization problem
        ↓
QIT Solver
```

`intake(data, strict=False)` classifies and validates without running a solver. Its JSON-serializable result reports `READY`, `NEEDS_CLARIFICATION`, `AMBIGUOUS`, `UNSUPPORTED`, or `INVALID`, with classification reasons, field mappings, missing fields, unconsumed fields, warnings, normalized input, and (only when ready) the canonical problem. `solve_intake(data, solver_id="auto", strict=False)` passes a ready canonical model to the existing `solve()` service; unsuccessful intake raises `IntakeError` with the structured result at `.result`.

The only objectives are `total_cost` / `min_total_cost` / `minimize_total_cost` for Resource Allocation and `makespan` / `min_makespan` / `minimize_makespan` for Scheduling. An explicitly supplied `problem_kind` or `problem_type` takes precedence when compatible. Without one, distinctive family fields determine classification; evidence for both families is ambiguous. Canonical problems with `problem_type` may omit `objective` because each canonical family fixes it. Other structured intake requires an objective. Missing capacities, processing times, or other required fields are reported; intake never estimates them. Canonical validators still check values and feasibility.

| Resource Allocation alias | Canonical field | Scheduling alias | Canonical field |
| --- | --- | --- | --- |
| `items` | `tasks` | `operations` | `jobs` |
| `resource_limits` | `capacities` | `workers` | `machines` |
| `costs` | `cost_matrix` | `durations` | `processing_times` |
| `eligible_resources` | `task_eligibility` | `eligible_machines` | `job_eligibility` |
| `allow_unassigned` | `drop_enabled` | `available_from` | `release_times` |
| `unassigned_penalty` | `drop_penalties` | `deadlines` | `due_dates` |

`unassigned_penalty` is a per-task mapping, matching canonical `drop_penalties`. Canonical and alias fields may coexist only if their values are equal. Unknown fields appear in `unconsumed_fields` and structured warnings; `strict=True` rejects them.

```bash
python3 -m qit_solver model examples/resource_allocation_intake.json
python3 -m qit_solver model examples/scheduling_intake.json --strict
python3 -m qit_solver solve-intake examples/resource_allocation_intake.json
python3 -m qit_solver solve-intake examples/scheduling_intake.json
```

`solve-intake --solver quantum_local` remains an explicit Resource Allocation request only. Scheduling has no quantum solver, and classification never routes based on solver fields.

## Local HTTP API (Task 8)

### Workforce Excel / CSV import (Task 17)

In **Gerçek İşletme Verileri**, choose **Excel / CSV yükle**. For CSV, upload
both employee and task files encoded as UTF-8 (a UTF-8 BOM is allowed). For
Excel, upload one `.xlsx` workbook with exactly `employees` and `tasks`
worksheets. The first row must contain the exact English headers in this order:

| Table / sheet | Required headers | Meaning |
| --- | --- | --- |
| `employees` | `name,capacity,hourly_cost,skills` | Employee name, nonnegative whole job capacity, nonnegative hourly cost, comma-separated skills |
| `tasks` | `name,duration_hours,required_skill` | Task name, positive duration in hours, required skill |

Use a dot for decimal values. Downloadable CSV and Excel templates contain the
same example: three employees and four tasks. The local import endpoint
`POST /v1/business/workforce/import` accepts either `employees` and `tasks`
multipart files or one `workbook` file. It returns safe preview rows, counts,
and Turkish issues with file/row/column when available; invalid uploads return
422 with `facts: null`. No canonical model or solver result is returned by
import. The user reviews the preview, explicitly transfers it into the
editable workforce form, then uses **Problemi Doğrula** and **Çöz**. The
existing Task 16 model, solver, validator, comparison, What-If, and JSON export
remain the decision path.

Files are limited to 1 MB each, 100 data rows per table, 500 characters per
cell, and a bounded decompressed Excel archive. Excel formulas and unsupported
cell types are rejected. Text that could become a spreadsheet formula is
rejected on import; generated templates contain only fixed safe examples.

### Production scheduling Excel / CSV import (Task 18)

In **Üretim Planı Oluştur**, choose **Excel / CSV yükle**. Upload two UTF-8 CSV
files (`machines` and `jobs`) or one `.xlsx` workbook with exactly `machines`
and `jobs` worksheets. The first row uses these exact headers in order:

| Table / sheet | Headers | Meaning |
| --- | --- | --- |
| `machines` | `name` | Unique machine name |
| `jobs` | `name,processing_times,eligible_machines` | Unique job name, JSON map of machine-specific positive durations, comma-separated eligible machine names |

For example, a job row can have `processing_times` set to
`{"CNC-1":6,"CNC-2":7}` and `eligible_machines` set to `CNC-1,CNC-2`.
The sets of machines in those two cells must match exactly. The downloadable
CSV and Excel templates contain the same solvable three-machine example.

`POST /v1/business/production/import` accepts `machines` and `jobs` multipart
files or one `workbook` file. It returns counts, safe preview rows, and Turkish
issues with file, row, and column; invalid data returns 422 and cannot be
approved. The import only previews data. After explicit approval, the values
enter the editable production form. **Problemi Doğrula** then uses the existing
intake and canonical validation boundary, followed by the existing solver and
independent validator when the user chooses **Çöz**. Machine eligibility is
derived from nonblank duration cells in the manual form. File size, row, cell,
Excel formula, cell type, and decompressed archive limits match the workforce
import boundary. No upload is stored or sent to an external service.

FastAPI exposes the existing intake and solver services without storing request state. Start locally with:

```bash
python scripts/start_local.py --port 8000
```

| Route | Behavior |
| --- | --- |
| `GET /health` | Process health only; no solver execution |
| `GET /v1/capabilities` | Families, modes, objectives, and registered adapter support |
| `POST /v1/model` | Task 7 modeling only; returns an IntakeResult, including non-ready statuses, with HTTP 200 |
| `POST /v1/solve` | Parses a canonical problem and returns the independently validated solver result |
| `POST /v1/solve-intake` | Uses Task 7 intake, then the existing solve service; non-ready intake returns an error |

For Resource Allocation intake:

```json
{"problem":{"problem_id":"allocation-api-example","objective":"min_total_cost","items":["A"],"resources":["R1"],"resource_limits":{"R1":1},"costs":{"A":{"R1":2}},"eligible_resources":{"A":["R1"]}},"solver":"auto","strict":false}
```

For Scheduling intake:

```json
{"problem":{"problem_id":"scheduling-api-example","objective":"min_makespan","operations":["A"],"machines":["M1"],"durations":{"A":{"M1":2}}},"solver":"compare","strict":false}
```

Send either example to `POST /v1/solve-intake`. `POST /v1/model` accepts `problem` and optional boolean `strict`; `POST /v1/solve` requires a canonical problem and accepts `solver`. Solve routes accept `auto`, `exact_reference`, `classical_heuristic`, `compare`, and `quantum_local`. Quantum is `EXPERIMENTAL_ONLY`, available only for Resource Allocation, and uses the existing local simulator and safety bounds. Explicit quantum requests may include a bounded `quantum` object with `quantum_strategy` (`fixed` or `parameter_search`), `shots`, `seed`, `gamma`, `beta`, `gamma_grid`, `beta_grid`, `max_parameter_evaluations`, and `max_total_shots`. The HTTP API has no unsafe exact option.

`POST /v1/solve` also accepts optional boolean `include_evidence`. When true, the isolated solver worker adds an `evidence` object after its own independent revalidation: `solver`, `requested_solver`, `solver_status`, `objective_name`, `objective`, `feasible`, `validation_status`, `objective_integrity_status`, `proof_status`, `evidence_class` (`VALIDATED_PROVEN_OPTIMAL`, `VALIDATED_FEASIBLE_CP_SAT`, `VALIDATED_FEASIBLE_HEURISTIC` or `VALIDATED_FEASIBLE_LOCAL_SIMULATOR`), `solver_wall_seconds` (solve time inside the worker), the quantum `seed` and a `limitations` note. For `cp_sat` it also carries `best_objective_bound`, `optimality_gap`, `solution_source` and `warm_start_fallback_reason`; a `WARM_START_PLAN` fallback is classed `VALIDATED_FEASIBLE_HEURISTIC`, because the plan comes from the EDD/SPT rules and not from CP-SAT search, and its `limitations` note says that CP-SAT returned no solution. Without the flag the response is unchanged. A result that fails revalidation, an invalid problem or an unsupported solver returns an error and never an `evidence` object. Example: `qit web` (binds 127.0.0.1), then `curl -s -X POST http://127.0.0.1:8000/v1/solve -H 'Content-Type: application/json' -d '{"problem": <examples/resource_allocation_sample.json>, "solver": "exact_reference", "include_evidence": true}'`.

Errors use `{"error":{"code":"...","message":"...","details":{}}}`. Invalid envelopes and canonical problems return 400; intake states needing clarification or ambiguous classification return 409 from solve-intake; unsupported intake, capabilities, exact safety limits, and solver or validation failures return 422; unexpected internal failures return 500. The model route returns its structured Task 7 status with HTTP 200. OpenAPI is available at `/openapi.json`. This is a local MVP API, not a production deployment.

## Approved problem drafts (Task 10)

`qit_solver.draft` adds a JSON-serializable `ProblemDraft` above Task-7 intake. `ProblemInterpreter` is a vendor-neutral protocol; `DeterministicProblemInterpreter` is an offline fixture interpreter with a limited vocabulary. It recognizes the two supported families and objectives, combines intent with structured parameters, and reports missing, ambiguous, or unsupported requirements. It does not call a solver or invent capacities, costs, or processing times. Each represented field has `USER_STATED`, `NORMALIZED`, `INFERRED`, or `DEFAULTED` evidence. Defaults come only from Task-7 canonical behavior, such as optional eligibility and the generated draft identifier.

`POST /v1/interpret` accepts `{"text":"...","data":{...}}` and returns `{ "draft": ..., "preview": ... }`. The preview is generated from draft fields. A draft begins with `approval_status: "PENDING"`; interpretation and preview cannot solve. `POST /v1/solve-draft` accepts `{"draft":{...},"approval":true,"solver":"auto"}`. It reinterprets the original text and data, compares the entire returned draft, runs strict Task-7 intake and canonical validation, then calls the existing solver and independent solution validator. Any edited draft must be interpreted again. No server-side state is retained.

The CLI preview workflow reads a JSON request file and emits the draft without solving:

```bash
python3 -m qit_solver interpret request.json
```

This deterministic interpreter is deliberately limited. Unrecognized wording may need structured input or clarification; it is not a general-purpose NLP provider. Quantum behavior and exact solver guards remain with the existing solver service.

### Verified LLM interpretation boundary (Task 11)

`qit_solver.llm_interpreter.LLMProvider` is a vendor-neutral protocol. A provider returns a JSON object with exactly `proposed_family`, `proposed_objective`, `extracted_fields`, `missing_information`, `ambiguities`, `unsupported_requirements`, and `evidence`. Evidence entries contain `field`, `value`, and a `source_excerpt` from the original text. Extra fields, including `approved`, `solver`, and solution claims, are rejected. The deterministic verifier checks family, objective, aliases, structured-data conflicts, finite values, textual evidence, numeric and entity grounding, unsupported requirements, and strict Task-7 intake. It produces the same `ProblemDraft` used by the deterministic interpreter. LLM drafts carry a self-contained verification representation; approved drafts are reconstructed and compared in full before intake and solving.

The default for `POST /v1/interpret` and `python3 -m qit_solver interpret request.json` remains `deterministic`. Explicit LLM selection uses `{"interpreter":"llm","provider":"openai"}` in the API, or `--interpreter llm --provider openai` in the CLI. Install `requirements.txt`, set `OPENAI_API_KEY` in the environment, set the server allowlist `QIT_LLM_PROVIDER=openai`, and optionally set `QIT_OPENAI_MODEL` (default `gpt-4.1-mini`). The OpenAI adapter uses one Responses API request, a JSON Schema proposal, a 30-second timeout, and zero SDK retries. It sends no tools or conversation state. `/v1/capabilities` lists `openai` only when the SDK and credentials are available **and** the provider is in `QIT_LLM_PROVIDER`. An explicit OpenAI failure never falls back to the deterministic interpreter. Interpretation never solves automatically; `solve-draft` still requires explicit approval and re-verifies the draft. Ordinary tests make no OpenAI calls; live acceptance requires `QIT_RUN_OPENAI_LIVE=1` as well as a key.

A second provider, `anthropic` (Claude, #523), sits beside OpenAI under the same rules: set `ANTHROPIC_API_KEY` (or, on a developer machine, run `ant auth login` and set `QIT_ANTHROPIC_USE_PROFILE=1` so the SDK uses that sign-in), add `anthropic` to `QIT_LLM_PROVIDER`, and optionally set `QIT_ANTHROPIC_MODEL` (default `claude-opus-5-5`). The adapter sends one Messages API request with a strict JSON Schema (open values travel as JSON text and are decoded back into the same proposal shape), no tools or conversation state, a 60-second timeout and zero SDK retries. A policy decline is re-run once on a fallback Anthropic model inside the same call (`fallbacks: "default"`); any other failure is reported, never replaced by the deterministic interpreter. Ordinary tests make no Anthropic calls; live acceptance (`tests/test_anthropic_live.py`) requires `QIT_RUN_ANTHROPIC_LIVE=1` as well as a key. Like `openai`, the SDK is a development dependency and stays out of the production `requirements.lock`.

#### LLM provider allowlist and data consent (K2, #366)

`QIT_LLM_PROVIDER` is a server-side, comma-separated allowlist of LLM providers. **Unset or empty means the LLM is off**: an API key alone never enables a provider, and with an empty list the OpenAI client is not even created. A request naming a provider outside the list is rejected with 422 `INTERPRETER_UNAVAILABLE` before any provider call. In the pilot, set it in `/etc/qit/pilot.env` (`deploy/pilot/pilot.env.example` ships it empty); keep `OPENAI_API_KEY` only in that root-owned `0600` file, never in the example file.

When an LLM provider is used, the user's description text is sent to an external third-party provider. Structured `data` is not sent by default: the provider receives `data={}` unless the request sets `"llm_data_consent": true`. The flag is valid only as a boolean and only with `"interpreter":"llm"`; it applies to that single request. Even then only recognized problem fields are sent, and `metadata` never is. The response carries `data_sent_to_provider` (true only if data was actually sent). The CLI uses the same allowlist and sends text only. The web application shows the LLM block only when the capability list is non-empty, with a permanent third-party warning and a consent checkbox that is cleared after every request.

## Local Web Application

Start the Turkish local application with:

```bash
python scripts/start_local.py
```

Open http://127.0.0.1:8000. The server binds to loopback by default. Load an example or enter Resource Allocation or Parallel Machine Scheduling data, validate the canonical preview, then solve. The optional description workflow uses the deterministic local interpreter and requires explicit approval of a ready draft before solving. The solver runs locally on the CPU; no API key, QPU, cloud service, or internet connection is required. OpenAI interpretation remains optional through the existing API when configured and allowed by `QIT_LLM_PROVIDER`; see the allowlist and data-consent notes above.

The **JSON ile Çöz ve Karşılaştır** panel (step 05) accepts a canonical problem JSON, or loads the built-in Resource Allocation or Scheduling example. **Çöz** sends it to `POST /v1/solve` with the selected solver and `include_evidence: true`. **Klasik ve Kuantumu Karşılaştır** runs `exact_reference`, `classical_heuristic` and `quantum_local` one after another. The panel fails closed: a result counts as success only when its evidence reports `validation_status` `VALID` and `feasible` true. Otherwise it shows the error code. The comparison table shows the validation status, objective, solver time and evidence class for each solver. It shows a gap only against an exact optimum that was proven in the same run. The quantum row is a local CPU simulator. It runs no QPU and uses no paid service, and it claims no optimality and no quantum advantage.

`qit web` (and `scripts/start_local.py`) binds only to a loopback address: `127.0.0.1`, `::1` or `localhost`. Any other `--host` exits with status 2. `--allow-non-loopback` overrides only this bind check and prints a warning, e.g. for a container whose port is forwarded to the host's loopback. **Security warning:** the web application and HTTP API have no authentication, authorization, TLS or rate limiting. They are not a remote-access service.

Independently of the launcher, the application itself guards every `/v1/*` route, also when Uvicorn is run directly. A request whose `Host` header is not `127.0.0.1`, `localhost` or `[::1]` (optionally with a port) is rejected with 400 `INVALID_REQUEST` before any solver or LLM provider starts. This blocks DNS rebinding and remote host names. A non-GET request with an `Origin` other than `http(s)://<Host>` is rejected the same way, which blocks cross-site requests from other web pages. Clients without an `Origin` header, such as `curl`, are unaffected. `/v1/solve`, `/v1/model`, `/v1/solve-intake`, `/v1/interpret`, `/v1/solve-draft`, `/v1/decision/*` and `/v1/business/workforce/model` require `Content-Type: application/json` (415 `UNSUPPORTED_MEDIA_TYPE` otherwise). They read at most 2 MiB of body (413 `REQUEST_TOO_LARGE`, checked while reading). Multipart imports keep their existing limits. This is a local MVP, not a production deployment.

## Decision Support

After validating a problem, the local web app explains each validated result with a cost breakdown or machine schedule, capacity or machine utilization, and a deterministic decision summary. Scheduling includes a horizontally scrollable Gantt view. The explanation is calculated by the Python service from the canonical problem and independently validated result; exact optimality language appears only for a completed exhaustive reference solve.

**Çözücüleri Karşılaştır** runs the safe exact reference solver when its search bound permits and the classical heuristic, then compares independently recalculated objectives. Quantum is excluded by default. **What-If Analizi** changes one resource capacity or makes one scheduling machine unavailable, solves the modified canonical problem, and shows its effect beside the retained **Temel Senaryo**. An infeasible scenario is reported without discarding the baseline. **JSON İndir** exports the canonical problem, validated result, provenance, and analysis metrics to a local file.

The decision endpoints are `POST /v1/decision/solve`, `/v1/decision/compare`, and `/v1/decision/scenario`. They reuse the existing solver and validator and require no OpenAI key, network service, QPU, or paid component.

Scenario infeasibility (#495, #496): when the modified problem is proven infeasible (exact
search, CP-SAT or a structural proof), `/v1/decision/scenario` returns HTTP 200 with
`impact.outcome` `PROVEN_INFEASIBLE`; when a heuristic finds no solution without
proving infeasibility, it returns `impact.outcome` `NO_SOLUTION_FOUND` with `proof`
null. When the classical allocation heuristic finds no solution for the request's
own problem (`/v1/solve` or the scenario baseline), the response is
`HEURISTIC_NO_ALLOCATION` (422) instead of a 500.

## Guided Real-World Workflows

The local web app begins with **Ne optimize etmek istiyorsunuz?** Choose **İşleri çalışanlara dağıt** to enter employees, daily job capacities, tasks, and assignment values, or **Üretim işlerini makinelere planla** to enter machines, production orders, and processing times. The labels you enter appear in the model preview, validated result, and what-if analysis. Value meanings and time units are display choices; the canonical resource-allocation and parallel-machine-scheduling models remain authoritative.

**Gelişmiş / Matematiksel Model** keeps the direct editors. QIT selects a deterministic solver automatically by default; exact and classical heuristic choices are available under **Çözüm yöntemi**. A local quantum simulation option appears only for supported small allocation models and remains `EXPERIMENTAL_ONLY`. Results include independently validated decision analysis, solver comparison, JSON export, and capacity or machine-availability scenarios. The optional deterministic **Probleminizi Anlatın** workflow still requires explicit draft approval before solving.

Run locally with `unset OPENAI_API_KEY` and `python scripts/start_local.py`. The guided workflows require no OpenAI API, external network, cloud, QPU, or paid service.

## Business Data Modeling

The workforce workflow defaults to **Gerçek İşletme Verileri**. Enter each employee's name, job capacity, hourly cost, and skills, plus each task's name, estimated duration in hours, and required skill. QIT deterministically derives a canonical resource-allocation problem, passes it through the existing intake and validation boundary, solves it with the existing selector and solvers, and explains the validated result. **Doğrudan Atama Değerleri** remains available for manually supplied assignment values.

A worker is eligible only when a required skill matches one of that worker's skills after Unicode NFKC normalization, whitespace collapse, and case folding. Matching is exact after this normalization; there is no fuzzy matching or LLM. Ineligible pairs become `task_eligibility` constraints, not expensive assignments. For each eligible pair, **estimated labor cost = employee hourly cost × task duration in hours**. The preview includes every pair's eligibility and derivation. Currency (TL, USD, EUR, or a custom label) is display metadata; it does not change the canonical costs. Duration input is in hours only.

For workforce What-If analysis, select an employee explicitly. QIT checks that the validated scenario result uses the requested canonical capacity before showing it.

The current recommendation uses only the entered labor cost, duration, skill, and capacity information. It does not model quality, fatigue, travel, labor rules, fairness, preferences, overtime, shifts, or safety. This local deterministic path needs no OpenAI key, network service, cloud, QPU, or paid API. Quantum remains `EXPERIMENTAL_ONLY` when the derived allocation model is within local simulator capability.

## Milestone P2-A: Business Data Ingestion & CP-SAT Entegrasyonu (TASK_OPT_22A-S2)

P2-A aşaması, işletme verilerini (CSV paketi, XLSX Excel çalışma kitabı, JSON veya ZIP arşivi) deterministik ve kayıpsız olarak alır (`QITBusinessIngestionV1` standardı), doğrular ve mevcut Milestone P1 CP-SAT çözücü motoruna bağlar.

### CLI Kullanımı (`solve-business` / `business-solve`)

Tek bir CLI komutu ile CSV dizini, Excel dosyası, JSON veya ZIP arşivi doğrudan çözülebilir:

```bash
# 1. CSV dizini ile çözüm
python3 -m qit_solver solve-business examples/business/minimal

# 2. Excel (.xlsx) ile çözüm
python3 -m qit_solver solve-business examples/business/minimal.xlsx

# 3. JSON formatı ile çözüm
python3 -m qit_solver solve-business examples/business/minimal.json

# 4. ZIP arşivi ile çözüm
python3 -m qit_solver solve-business examples/business/minimal.zip

# 5. Açık CSV dosya bayrakları ile çözüm
python3 -m qit_solver solve-business \
  --resources examples/business/minimal/resources.csv \
  --tasks examples/business/minimal/tasks.csv \
  --costs examples/business/minimal/costs.csv \
  --metadata examples/business/minimal/metadata.csv \
  --solver cp_sat \
  --cp-sat-time-limit 10.0 \
  --cp-sat-workers 1

# Alias komutu (aynı işlev)
python3 -m qit_solver business-solve examples/business/minimal.zip
```

#### Örnek Başarılı CLI Çıktısı (Exit Code 0)

```json
{
  "problem_id": "p2a-minimal-sample",
  "schema_version": "QITBusinessIngestionV1",
  "canonical_sha256": "3a2c782cff13c91d08136dc24fca87a12eeedfe75366488f57ec83956e2fec7e",
  "canonical_digest": "QIT_BIZ_V1:3a2c782cff13c91d08136dc24fca87a12eeedfe75366488f57ec83956e2fec7e",
  "hash_domain": "QIT_BIZ_V1:",
  "counts": {
    "resources": 2,
    "tasks": 2,
    "costs": 3
  },
  "solver_id": "cp_sat",
  "requested_solver_mode": "auto",
  "solver_status": "OPTIMAL",
  "is_feasible": true,
  "validation_status": "VALID",
  "total_cost": 35.0,
  "assignment": {
    "task_1": "res_1",
    "task_2": "res_2"
  },
  "dropped_tasks": [],
  "resource_usage": {
    "res_1": 1,
    "res_2": 1
  },
  "resource_workload": {
    "res_1": 4,
    "res_2": 5
  },
  "solver_result": { ... }
}
```

#### CLI Hata Durumları ve Çıkış Kodları

- **0**: Başarılı çözüm; yapılandırılmış JSON stdout'a yazılır.
- **1**: CLI sözdizimi / eksik parametre hatası (örn. hem path hem açık bayrakların verilmesi veya zorunlu bayrakların eksik olması).
- **2**: Veri doğrulama, dosya bulunamama veya kısıt ihlali hatası. Kaynak-konumlu Türkçe hata mesajı stderr'e yazılır:
  ```text
  Hata [INVALID_NUMBER_FORMAT]: 'cost' sonlu ve negatif olmayan bir sayı olmalıdır. (dosya: costs.csv, satır: 2, hücre: C2, alan: cost, değer: '-10.0')
  ```
- **3**: Beklenmeyen sistem hatası.

---

### HTTP API Kullanımı

FastAPI HTTP servis uç noktaları, hem `application/json` hem de `multipart/form-data` dosya yüklemelerini kabul eder. İstekler izole Linux alt-süreçlerinde (`_execute`, `RLIMIT_AS` bellek sınırı ve zaman aşımı koruması) çalıştırılır.

#### 1. Uçtan Uca Çözüm: `POST /v1/business/allocation/solve` (Alias: `POST /v1/business/solve`)

**JSON İsteği (curl):**
```bash
curl -X POST http://127.0.0.1:8000/v1/business/allocation/solve \
  -H "Host: 127.0.0.1:8000" \
  -H "Content-Type: application/json" \
  -d @examples/business/minimal.json
```

**Multipart ZIP Yüklemesi (curl):**
```bash
curl -X POST http://127.0.0.1:8000/v1/business/allocation/solve \
  -H "Host: 127.0.0.1:8000" \
  -F "bundle=@examples/business/minimal.zip;type=application/zip" \
  -F "solver=cp_sat" \
  -F "cp_sat_time_limit=15.0"
```

**Multipart CSV Paketi Yüklemesi (curl):**
```bash
curl -X POST http://127.0.0.1:8000/v1/business/allocation/solve \
  -H "Host: 127.0.0.1:8000" \
  -F "resources=@examples/business/minimal/resources.csv;type=text/csv" \
  -F "tasks=@examples/business/minimal/tasks.csv;type=text/csv" \
  -F "costs=@examples/business/minimal/costs.csv;type=text/csv" \
  -F "metadata=@examples/business/minimal/metadata.csv;type=text/csv"
```

#### 2. Yalnızca Doğrulama ve İçe Aktarma: `POST /v1/business/allocation/import` (Alias: `POST /v1/business/import`)

Solver çalıştırmadan veriyi doğrular, kanonik hash ve özetleri döner:
```bash
curl -X POST http://127.0.0.1:8000/v1/business/allocation/import \
  -H "Host: 127.0.0.1:8000" \
  -H "Content-Type: application/json" \
  -d @examples/business/minimal.json
```

#### 3. Şablon İndirme: `GET /v1/business/allocation/template/{kind}`

Desteklenen türler: `resources`, `tasks`, `costs`, `metadata`, `excel`, `zip`, `json`.
```bash
# Excel şablonu indir
curl -O http://127.0.0.1:8000/v1/business/allocation/template/excel -H "Host: 127.0.0.1:8000"

# ZIP CSV şablon paketi indir
curl -O http://127.0.0.1:8000/v1/business/allocation/template/zip -H "Host: 127.0.0.1:8000"
```

#### HTTP Hata Yanıt Yapısı

Bir hata oluştuğunda fail-closed prensibiyle kaynak-konumlu detaylar sunulur:
```json
{
  "error": {
    "code": "DROP_POLICY_VIOLATION",
    "message": "allow_drop etkin olan görev 'task_1' için drop_penalty zorunludur.",
    "details": {
      "issue": {
        "code": "DROP_POLICY_VIOLATION",
        "file": "tasks.csv",
        "sheet": "tasks",
        "row": 2,
        "column": "drop_penalty",
        "cell": "E2",
        "field": "drop_penalty",
        "value_preview": null,
        "message": "allow_drop etkin olan görev 'task_1' için drop_penalty zorunludur."
      },
      "issues": [ ... ]
    }
  }
}
```
HTTP durum kodları: `400` (sözdizimi/parametre), `404` (şablon bulunamadı), `413` (boyut/zip bomb sınırı), `415` (desteklenmeyen medya türü), `422` (veri validasyonu).

---

### Web Arayüzü Kullanımı (TASK_OPT_22A-S3)

Teknik olmayan kullanıcıların tarayıcı üzerinden kolayca optimizasyon yapabilmesi için yerel web arayüzüne **P2-A İşletme Dosyası ile Kaynak Atama ve Optimizasyon** paneli entegre edilmiştir.

#### Yerel Başlatma ve Erişim
```bash
python3 -m qit_solver web --port 8000
# veya
python scripts/start_local.py --port 8000
```
Tarayıcınızdan `http://127.0.0.1:8000/` adresini açın.

#### Adım Adım Kullanım Yolculuğu
1. **Hedef Kartı Seçimi**: Ana ekranda yer alan **"İşletme Dosyası ile Dağıt (P2-A)"** kartına tıklayarak doğrudan P2-A paneline gidebilirsiniz.
2. **Dosya Yükleme**:
   - **Tekil Dosya Yükle**: Excel çalışma kitabı (`.xlsx`), ZIP arşivi (`.zip`) veya JSON (`.json`) dosyanızı seçin.
   - **Ayrı CSV Dosyaları Yükle**: `resources.csv`, `tasks.csv`, `costs.csv` (ve opsiyonel `metadata.csv`) dosyalarını ilgili alanlara yükleyin.
   - **Hızlı Test**: **Örnek Veri Yükle** butonuna basarak örnek minimal JSON verisini otomatik olarak form alanına doldurabilirsiniz.
   - **Şablonlar**: Panel üzerindeki indirme bağlantılarını kullanarak Excel, ZIP, JSON ve CSV şablonlarını bilgisayarınıza indirebilirsiniz.
3. **Veriyi Doğrula**: **"Veriyi Doğrula"** butonuna basarak verinizin kurallara uygunluğunu (`POST /v1/business/allocation/import`) alt-süreç izolasyonunda test edin. Doğrulama başarılı olduğunda problem ID, kaynak, görev ve maliyet sayıları ile kanonik SHA-256 digest gösterilir ve optimizasyon butonu etkinleşir.
4. **Optimizasyonu Başlat**: **"Optimizasyonu Başlat"** butonuna basarak CP-SAT çözücüyü çalıştırın.
5. **Sonuçların İncelenmesi ve İndirilmesi**:
   - Çözüm durumunu (`OPTIMAL` / `FEASIBLE`), toplam maliyeti, görev-kaynak atama tablosunu ve kaynak iş yüklerini inceleyin.
   - **Sonucu İndir (JSON)**: Doğrulanmış tam çözüm nesnesini (`qit-solution-{id}.json`) indirin.
   - **Atama Tablosunu İndir (CSV)**: Atama eşleşmelerini içeren CSV tablosunu (`qit-assignment-{id}.csv`) indirin.
6. **Hata Bildirimleri**: Dosyada kural ihlali veya hatalı veri varsa (örn. negatif maliyet, eksik alan, boyut aşımı), hata paneli dosya adı, sayfa, satır, hücre ve alan bilgilerini Türkçe rehberlik mesajıyla açıkça gösterir.
