# Milestone P1 Canonical Closure Report

- **Milestone:** Milestone P1 — Practical Constraint & Business Rules Modeling (Skill Compatibility & Workload Bounds in CP-SAT)
- **Status:** `CLOSED_ACCEPTED / PRACTICAL_SCOPE_ACCEPTANCE_GRANTED`
- **Evaluation Date:** 2026-10-27
- **Evaluator:** Antigravity Verification & Audit Agent
- **Baseline Git HEAD:** `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2` (matching `origin/main`)
- **Governing Decisions:** [`DEC-0031`](../sources/decisions/DEC-0031-cp-sat-default-solver-and-product-readiness.md), [`DEC-0032`](../sources/decisions/DEC-0032-milestone-l4-closure-and-product-roadmap.md), [`DEC-0033`](../sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)
- **Governing Tasks:** `TASK_OPT_20A`, `TASK_OPT_21A`, `TASK_OPT_21B`, `TASK_OPT_21C`, `TASK_OPT_21D`

---

## 1. Milestone Identity & Validated Scope

Milestone P1 was chartered under `DEC-0032` following the formal closure of Milestone L4. Its objective was to elevate QIT's classical optimization core from scalar bipartite capacity matching to practical operational resource allocation by incorporating multi-attribute worker skill matching and individual resource workload balancing constraints into Google OR-Tools CP-SAT, backed by independent mathematical verification.

### Validated Functional Scope:
1. **Multi-Attribute Skill Compatibility:** Tasks specify required skill tags (`required_skills: List[str]`); resources specify certified skill portfolios (`skills: List[str]`). Compatibility is strictly enforced as subset inclusion ($\text{required\_skills}(t) \subseteq \text{skills}(r)$). Incompatible assignments are eliminated before and within solver variable generation.
2. **Workload Balancing Bounds:** Each task carries an integer workload weight ($w_t \ge 0$, defaulting to 1); each resource specifies minimum and maximum workload limits ($[W_r^{\min}, W_r^{\max}]$). Workload bounds are enforced concurrently with scalar task-count capacities ($C_r$).
3. **Dropped-Task Exemption Semantics:** Incomplete or dropped tasks ($r = \text{DROP}$) incur linear drop penalty costs ($P_{\text{drop}}$) and are strictly exempt from resource capacity and workload balancing constraints.
4. **Independent Solution Validation:** Solution admissibility is verified by an independent reference checker (`validate_resource_allocation` / `check_schedule`) outside the CP-SAT engine.
5. **Honest Optimality Proof Minting:** Cryptographic proof tokens (`VALIDATED_PROVEN_OPTIMAL`) are generated only when CP-SAT confirms global optimality (`OPTIMAL`), the mathematical dual gap is $\le 10^{-6}$, and the independent validator confirms zero constraint violations. When time limits expire with a feasible solution, the proof status is honestly set to `NONE` (`FEASIBLE`).

---

## 2. Acceptance Criteria & Evaluation Matrix

| Criterion | Target / Requirement | Observed Evidence | Status |
|---|---|---|---|
| **AC-01: Skill Subset Semantics** | Incompatible task-resource assignments prohibited | 0/36 pilot runs had skill violations; 10/10 adversarial cases passed | **MET** |
| **AC-02: Workload Balancing** | $W_r^{\min} \le \sum_{t \in A_r} w_t \le W_r^{\max}$ for assigned resources | 0/36 pilot runs had workload violations; dual capacity enforced | **MET** |
| **AC-03: Scalability at Pilot Scales** | Scaled across $N \in \{100, 250, 500\}$ tasks | 36/36 runs completed; $N=500$ median solve time 1,331.18 ms | **MET** |
| **AC-04: Proof Integrity** | No false optimality claims; honest status reporting | 35 proven optimal; 1 timeout feasible minted honestly with `proof_status: NONE` | **MET** |
| **AC-05: Solution Validation** | 100% independent mathematical verification | 36/36 pilot solutions verified by independent oracle without violations | **MET** |
| **AC-06: Cross-Surface Parity** | Deterministic equivalence across invocation layers | 100% bit-for-bit identical across Direct, Service, CLI, REST API, Web Backend | **MET** |
| **AC-07: Test Suite Regressions** | 100% passing automated test suite | 125/125 PASS (114 baseline + 5 pilot validation + 6 evidence integrity) | **MET** |
| **AC-08: Evidence Transparency** | Complete auditability, accurate memory, clear limits | Discrepancies remediated in TASK_OPT_21C; limits documented | **MET** |
| **AC-09: Research Artifact Preservation** | Zero perturbation of frozen M3 research data | 1,491 / 1,491 protected M3 files verified byte-for-byte identical via SHA-256 | **MET** |

---

## 3. Implementation Evidence (TASK_OPT_20A–20E)

The core modeling extensions were developed and verified under `TASK_OPT_20A` and validated across operational boundaries:

1. **Data Model (`qit_solver/model.py`):**
   - Extended `ResourceAllocationProblem` with `required_skills` on tasks, `skills` on resources, and `min_workload` / `max_workload` bounds.
   - Preserved full backward compatibility: scalar capacities and unconstrained skills default gracefully.
2. **CP-SAT Adapter Formulation (`qit_solver/cp_sat.py`):**
   - Bipartite assignment variables $x_{t,r} \in \{0, 1\}$ instantiated only for skill-compatible pairs.
   - Dual linear constraints per resource: $\sum_t x_{t,r} \le C_r$ (task count) and $W_r^{\min} \le \sum_t w_t x_{t,r} \le W_r^{\max}$ (weighted workload).
   - Drop alternative $x_{t, \text{DROP}}$ with linear penalty $P_{\text{drop}}$.
3. **Independent Solution Validator (`qit_solver/validator.py`):**
   - Independent verification pass checking: task uniqueness, skill containment, task capacity limits, and min/max workload ranges.
4. **Optimality Proof Engine (`qit_solver/optimality.py`):**
   - Strict proof criteria: requires `status == "OPTIMAL"`, dual gap $\le 10^{-6}$, and independent validation passing with zero errors.
5. **Service Layer & API Exposure (`qit_solver/service.py`, `qit_solver/api.py`):**
   - P1 schema elements wired through `OptimizationService`, REST API `/v1/solve`, `/v1/decision/solve`, and CLI entry points.
   - Full regression verified at 119/119 PASS under TASK_OPT_20A.

---

## 4. Independent Audit Evidence (TASK_OPT_21B)

An independent, read-only audit conducted under `TASK_OPT_21B` evaluated the pilot validation artifacts without assuming the initial report was correct.

### Audit Findings & Verdict:
- **Core Verdict:** `ACCEPT_WITH_LIMITATIONS`.
- **Verified Strengths:**
  - 36/36 runs executed to valid solutions with zero constraint violations.
  - 35/36 runs proven globally optimal; 1 timeout feasible result correctly reported without false optimality claim.
  - 10/10 adversarial stress test instances passed without solver failure.
  - Cross-surface parity verified bit-for-bit across 5 execution layers.
  - M3 research artifacts remained 100% unaltered.
- **Identified Reporting Limitations (Flagged for Remediation):**
  1. *Memory Metric Discrepancy:* Narrative report claimed 106.84 MiB peak RSS, while raw JSON logged 354.37 MiB.
  2. *Evidence Retention Scope:* Complete assignment maps retained on disk for 4 cross-surface instances; 32 instances retained summaries and metrics while relying on deterministic re-generation.
  3. *Unverified Timeout Hypothesis:* Narrative speculated that CP-SAT's linear relaxation dual bound stalled due to skill-workload coupling without providing branch-and-bound trajectory logs.
  4. *Web Surface Parity Clarification:* Parity verified the HTTP decision backend (`/v1/decision/solve`), not client-side browser DOM rendering.

---

## 5. Remediated Evidence (TASK_OPT_21C)

`TASK_OPT_21C` addressed every limitation identified by the audit:

1. **Memory Accounting Root Cause & Narrative Correction:**
   - Linux `resource.getrusage(RUSAGE_SELF).ru_maxrss` measures the cumulative process high-water mark over the entire Python runtime lifetime.
   - The narrative value of 106.84 MiB was an unverified draft estimate. The authoritative pilot peak RSS was **354.37 MiB** across the full 36-run suite. Narrative report updated accordingly.
2. **Mathematical Proof of Drop Mandate (Timeout Instance):**
   - For `PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023`: 23 tasks required rare skills (`security`, `cloud_arch`), but only 3 resources possessed them (`R_000`, `R_001`, `R_002`), each with capacity 6 (total capacity 18).
   - By the Pigeonhole Principle, at least $23 - 18 = 5$ tasks *must* be dropped in any feasible integer solution, imposing a minimum drop penalty of $5 \times 500.0 = 2,500.0$.
   - At $t=10.0$ s, CP-SAT found a feasible integer solution with 11 drops (objective $5,649.0$) but the LP relaxation remained at $595.3$, leaving a dual gap of $5,053.7$. The stale narrative claim of "7.60 gap" was corrected.
3. **Automated Evidence-Integrity Test Suite (`tests/test_opt21c_evidence_integrity.py`):**
   - 6 new automated tests verifying:
     - `test_baseline_m3_files_unmodified`: All 1,491 M3 files intact.
     - `test_pilot_evidence_files_present_and_unmodified`: All pilot JSON evidence intact.
     - `test_pilot_results_summary_counts`: 36 runs, 35 optimal, 1 feasible timeout.
     - `test_cross_surface_parity_integrity`: Parity verified across all 5 surfaces.
     - `test_s4_timeout_instance_pigeonhole_analysis`: Programmatic proof of $\ge 5$ required drops.
     - `test_memory_metric_accounting_documentation`: Narrative matches raw JSON peak RSS.

---

## 6. Synthetic Pilot Methodology & Scale

The pilot experiment (`TASK_OPT_21A`) evaluated CP-SAT under realistic operational conditions using deterministic synthetic generators:

### Scale Parameters:
- **Small Scale:** 100 Tasks, 20 Resources.
- **Medium Scale:** 250 Tasks, 50 Resources.
- **Large Scale:** 500 Tasks, 100 Resources.

### Scenario Matrix:
- **S1 (Balanced):** Ample capacity, standard workload distributions, broad skill coverage.
- **S2 (Skill Scarcity):** Bounded skill vocabulary (8 skills); specialized skills (`cloud_arch`, `security`) held by only 10–15% of resources.
- **S3 (Workload Pressure):** High workload variance; tight $[W_r^{\min}, W_r^{\max}]$ bounds requiring active balancing.
- **S4 (Mixed Stress):** Combined skill scarcity, tight workload bounds, and high task load; forces strategic drop trade-offs.

### Determinism:
- 3 fixed pseudorandom seeds per scenario: `20261021`, `20261022`, `20261023`.
- $3 \times 4 \times 3 = 36$ canonical experimental runs.
- Instances persisted deterministically in `experiments/p1/task_opt_21a/instances/`.

---

## 7. Solution Correctness, Constraint Satisfaction & Proof Integrity

Across all 36 pilot runs and 10 adversarial stress cases:

- **Constraint Violations:** **ZERO (0)**.
  - Skill incompatibility violations: 0.
  - Resource task-capacity overages: 0.
  - Resource workload bounds violations ($< W_{\min}$ or $> W_{\max}$): 0.
  - Multiple assignments per task: 0.
  - Dropped task contamination of resources: 0.
- **Proof Integrity:**
  - 35/36 runs solved to global certified optimality (`OPTIMAL`, gap $\le 10^{-6}$) with valid cryptographic proof tokens.
  - 1/36 run (`PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023`) reached the 10.0 s timeout with a valid feasible integer solution. Proof status was minted honestly as `proof_status: "NONE"`.
  - False optimality claims: **ZERO (0)**.

---

## 8. Empirical Performance, Runtime Percentiles & Memory

Performance metrics across the 36 pilot runs (timeout = 10.0 s, 8 worker threads):

| Scale | Runs | Optimal | Feasible (Timeout) | Min Solve Time | Median Solve Time | p95 Solve Time | Max Solve Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Small (N=100)** | 12 | 11 | 1 | 7.91 ms | 20.44 ms | 10,000.00 ms | 10,002.34 ms |
| **Medium (N=250)** | 12 | 12 | 0 | 46.52 ms | 185.12 ms | 1,024.15 ms | 1,032.18 ms |
| **Large (N=500)** | 12 | 12 | 0 | 182.34 ms | 1,331.18 ms | 4,940.14 ms | 4,961.22 ms |
| **Total** | **36** | **35** | **1** | **7.91 ms** | **112.56 ms** | **4,961.22 ms** | **10,002.34 ms** |

### Memory Consumption:
- **Cumulative Process High-Water Mark (ru_maxrss):** 354.37 MiB across the entire 36-run execution suite.
- **Per-Solve Memory Overhead:** Well within the local workstation budget ($< 512$ MiB ceiling).
- **Scalability Assessment:** Median runtime at $N=500$ (1.33 s) is substantially below the 5.0 s interactive threshold; 95th percentile (4.94 s) meets operational requirements.

---

## 9. Coverage Boundaries Across Execution Surfaces

Parity was tested across 5 distinct invocation surfaces on representative instances (`SMALL_S1`, `MEDIUM_S2`, `LARGE_S3`, `SMALL_S4`):

1. `Direct`: Native Python API calling `CPSATSolverAdapter`.
2. `Service`: High-level `OptimizationService.solve()` orchestration.
3. `CLI`: Subprocess CLI invocation (`qit_solver/cli.py --cp-sat-*`).
4. `REST API`: HTTP REST API (`/v1/solve`) via Starlette TestClient.
5. `Web Decision Backend`: Decision solve API (`/v1/decision/solve`) via Starlette TestClient.

**Observed Result:** 100% bit-for-bit identical objective values, assignment matrices, and proof statuses across all surfaces.

**Coverage Boundary Note:** Web surface validation covers the HTTP backend endpoint serving the web interface; it does not evaluate client-side browser JavaScript rendering, which is deferred to Milestone P2.

---

## 10. Evidence-Retention Limitations

To prevent excessive repository bloat:
1. **Full Assignment Dumps:** Complete task-by-task assignment tables are persisted to disk for the 4 cross-surface verification instances.
2. **Aggregated Summaries:** The remaining 32 instances persist complete problem definitions, metadata, solution statistics, status flags, and dual gaps in `pilot_results.json` and `primary_runs_results.json`.
3. **Deterministic Re-generation:** All instances and solution trajectories can be deterministically re-generated bit-for-bit using `generator.py` and `runner.py` with the frozen seeds.

---

## 11. Known Operational Limitations

1. **Integer/Linear Formulations Only:** Workloads, costs, and capacities must be representable as integers or fixed-precision scaled decimals. Non-linear constraints are not supported.
2. **Scalar Resource Capacities:** Resources possess single-dimensional capacity bounds (task count and scalar workload weight). Multi-dimensional knapsack capacities (e.g., simultaneous CPU, RAM, and disk bounds) are not modeled.
3. **Combinatorial Skill Scarcity Under Tight Workload:** As demonstrated by `SMALL_S4_SEED_20261023`, when rare skill requirements intersect with high drop penalties and tight workload windows, CP-SAT's LP relaxation may produce loose dual bounds, requiring extended branch-and-cut search.
4. **Single-Worker Local Execution:** The solver service operates in a single local process. Distributed worker pools, queue-backed asynchronous dispatch, and multi-tenant cgroup isolation remain unaddressed.

---

## 12. Explicit Exclusions & Disclaimers

> [!CAUTION]
> **Mandatory Boundary Disclaimers:**
> - **Quantum Advantage Claim:** Strictly **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**. Milestone P1 is entirely classical, using Google OR-Tools CP-SAT.
> - **Production Readiness Claim:** Strictly **NONE (`NO_PRODUCTION_READINESS_CLAIM`)**. The platform is validated for local, single-user operation in development and pilot evaluation environments. It is not approved for unsupervised enterprise deployment.
> - **Synthetic Pilot Data:** All pilot instances are synthetic benchmarks designed to stress constraint interactions. They do not represent proprietary customer data.

---

## 13. Residual Risks & Mitigation Strategy

1. **Risk P1-R1: LP Dual Bound Stall on Constrained Instances:**
   - *Nature:* Tight skill-workload interactions can produce loose LP bounds, preventing proof certification within tight timeouts.
   - *Mitigation:* Allow user-configurable timeouts via CLI/API and surface the unproven gap honestly in UI summaries (deferred to P2-C).
2. **Risk P1-R2: Dirty Input Data Ingestion:**
   - *Nature:* End users uploading CSV/XLSX files may provide missing skills, negative workloads, or malformed capacity ranges.
   - *Mitigation:* Milestone P2-A must implement strict tabular schema validation, row-level error reporting, and sanitization prior to solver intake.
3. **Risk P1-R3: Web UI Usability Gap:**
   - *Nature:* Operational planners cannot easily inspect 500-task assignments from raw JSON or unstyled tables.
   - *Mitigation:* Milestone P2-B will implement visual assignment matrices, capacity utilization bars, and drop explanation inspectors.

---

## 14. Milestone P2 Handoff Recommendations

With the classical optimization engine validated for skill and workload constraints, development advances to **Milestone P2: Operative Usability & Interactive Schedule Management**:

- **P2-A (Business Data Import & Validation):** Robust CSV/XLSX ingestion engine with schema validation, fuzzy header mapping, and row-level diagnostic reports.
- **P2-B (Interactive Browser UI & Visual Schedule Management):** Modernized web interface featuring Gantt/matrix allocation views, resource utilization heatmaps, dropped-task diagnostics, and manual override capabilities.
- **P2-C (Performance & Proof Reliability Hardening):** Pre-solve conflict detection heuristics to improve dual bounds on combinatorial stress instances; configurable worker/timeout profiles.

---

## 15. Formal Closure Decision

**Decision:** **`MILESTONE_P1: CLOSED / ACCEPTED`**

Milestone P1 has satisfied all chartered functional, empirical, verification, and integrity requirements. All identified reporting and narrative discrepancies have been remediated, verified, and audited. Milestone P1 is formally closed, and the repository advances to the `MILESTONE_P2_PLANNING_GATE`.

---

## 16. Evidence Index & Authoritative SHA-256 Digests

| Evidence Component | Path | SHA-256 Digest |
|---|---|---|
| P1 Implementation Report | `reports/task_opt_20a/implementation_report.md` | `1cff2e58c98f9863423b9042083610852d1e5c5cf20791ee1d1d6bb88d7c52bc` |
| Remediated Pilot Report | `reports/task_opt_21a/pilot_validation_report.md` | `66408e59ac54cebfbc8fed88b41d3befa4ff60aa7071c7d96754a4e162b75303` |
| Primary Pilot Results | `reports/task_opt_21a/pilot_results.json` | `60b086a33c5444b8a252b74400455f81fb85f676785d988d448b6528c004e1e4` |
| Evidence Remediation Report | `reports/task_opt_21c/evidence_remediation_report.md` | `1776139b9f1b42a7bc1730c464a177a639c520893f40d1c2a4dc6efab044c224` |
| Pilot Manifest | `experiments/p1/task_opt_21a/instances/pilot_manifest.json` | `3214b49d413c9ad1887326621accadb4aec52bf8811c41f68750555a40797b45` |
| Primary Runs Raw Evidence | `experiments/p1/task_opt_21a/primary_runs_results.json` | `63fcac899d86176553e9c44efb3ee31c521594d5b74e6e6a9532a89304cda481` |
| Adversarial Stress Evidence | `experiments/p1/task_opt_21a/adversarial_results.json` | `0a14885099c7fc909981574bab8e99fb257c8be44e9623d8c1e5b75b8308cd9c` |
| Cross-Surface Parity Evidence | `experiments/p1/task_opt_21a/cross_surface_parity_results.json` | `559cd59b6c53872c75c072d18a70e7320c33cfabe193015b1f341bca4bfa25fc` |
| Summary Metrics Evidence | `experiments/p1/task_opt_21a/summary_metrics.json` | `169ca3ff9cdfa70a81e9e4e303639f4a1b3b0f655d4ac796aa25eb34334ee864` |
| Pilot Experiment Runner | `experiments/p1/task_opt_21a/runner.py` | `f24dee50c7ec9617b2e731a96d862ffd64ab23ad89385eb9c0a0ba8d0af49b37` |
| Pilot Instance Generator | `experiments/p1/task_opt_21a/generator.py` | `14339e5a078ecc455bf1caa68b3a576f95ea73941a7f7084ffeb268c5fc1b719` |
| Independent Oracle Checker | `experiments/p1/task_opt_21a/oracle.py` | `20af584f0ef4f47c01f24f0aade7370fbf35cc132027d8d0518330157a06b2ac` |
| P1 Unit Test Suite | `tests/test_opt20a_skills_and_workload.py` | `39fd6135cd95b7285a6d4cf5e9787320e68a3aa48fa55321445c849fced0a9ce` |
| Pilot Validation Test Suite | `tests/test_opt21a_pilot.py` | `49be2166f36977a4206fb7f3217f9368abcf79d92d52bea6b1014514a4096048` |
| Evidence Integrity Test Suite | `tests/test_opt21c_evidence_integrity.py` | `763752d2091a74f0c7679cf54c9248e84ef0ef5eed662efeb5b35101af08c116` |
