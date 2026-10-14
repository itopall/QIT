# QIT — Task 31A: Resource Budget Path Erratum (v1)

**Document Type:** Formal Protocol Erratum & Traceable Amendment  
**Version:** `v1.0.0-erratum`  
**Date:** 2026-10-15  
**Governing Milestone:** Task 31 (Benchmark Campaign)  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md)  
**Reference Protocol:** [`experiments/task31a/resource_budget.md`](resource_budget.md) (Version `v1.0.0-task31a-canonical`)  
**Frozen Resource Budget SHA-256:** `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f`  
**Frozen Freeze Manifest SHA-256:** `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`  
**Status:** `FROZEN_PROTOCOL_AMENDMENT`  
**Execution Authorization:** Task 31D execution remains **`NOT_AUTHORIZED`**.

---

## 1. Objective and Context

During the preflight scientific integrity audit for Task 31D (Task 31D-P0), a typographical discrepancy was identified in the frozen Task 31A resource budget specification ([`experiments/task31a/resource_budget.md`](resource_budget.md)):

- **Original Frozen Path:** [`experiments/task31a/resource_budget.md` line 35](resource_budget.md#L35) records:
  ```markdown
  - **Dedicated Database File:** experiments/task31b/budget.sqlite3.
  ```
  and line 41 records:
  ```markdown
  budget.sqlite3 will only be initialized upon authorized Task 31B startup.
  ```
- **Correct Execution Path:** `experiments/task31d/budget.sqlite3`.

Because all four constituent protocol documents of Task 31A are cryptographically sealed in [`experiments/task31a/freeze_manifest.md`](freeze_manifest.md) and their hashes are bound in downstream contracts, the original text of `resource_budget.md` is **NOT** modified or overwritten. This erratum provides the canonical, traceable correction governing downstream execution.

---

## 2. Root Cause Analysis

In the initial exploratory planning of the Task 31 campaign, Task 31 was structured as a two-phase protocol: Task 31A (Preregistration & Protocol) and Task 31B (Execution). Consequently, the budget ledger was tentatively scoped under `experiments/task31b/`.

During operational orchestration, the campaign was formally decoupled into four modular, gated work packages to enforce strict blinding and firewall principles:
1. **Task 31A:** Protocol specification, statistical analysis plan, fixture generation envelope, resource budget, and freeze manifest.
2. **Task 31B:** Deterministic fixture generation, classical screening, independent oracle validation, and dataset freeze. (Completed with zero QAOA executions; correctly created no database ledger).
3. **Task 31C:** Controlled classical benchmark across all 32 fixtures (CP-SAT, DFS, Greedy, Randomized Search). (Completed with zero QAOA executions).
4. **Task 31D:** Controlled ideal QAOA statevector transfer experiment.

Because Task 31B was strictly confined to classical fixture synthesis, no quantum evaluations occurred and no budget ledger was created in `experiments/task31b/`. The fail-closed SQLite budget guard belongs exclusively to the quantum evaluation phase in Task 31D.

---

## 3. Corrective Specification for Task 31D

When Task 31D is formally authorized for execution:

1. **Ledger Location:** The dedicated, isolated SQLite database file must be created at:
   ```text
   experiments/task31d/budget.sqlite3
   ```
2. **Historical Ledger Isolation:**
   - `experiments/task29h/budget.sqlite3` ($2/2$ completed evaluations; SHA-256 `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8`) remains untouched and read-only.
   - `experiments/task30d/budget.sqlite3` ($10/10$ completed evaluations; SHA-256 `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303`) remains untouched and read-only.
   - The new Task 31D ledger must be completely isolated and initialized with zero inherited records.
3. **Budget Guard Semantics:**
   - Total evaluations hard cap: **32**.
   - Per-fixture evaluation hard cap: **1**.
   - Atomic reservation: `PRAGMA synchronous=FULL`, `BEGIN IMMEDIATE`, disk commit before statevector calculation.
   - Fail-closed behavior: Any unhandled exception during evolution permanently consumes the slot reservation, preventing unrecorded retries.

---

## 4. Scientific Impact Assessment

This administrative erratum has **ZERO** impact on the scientific integrity of the preregistered experiment:

| Dimension | Assessment | Impact |
| :--- | :--- | :---: |
| **Primary Hypothesis ($T_0$)** | Exact one-sided binomial sign test ($H_0: \Pr(\Delta P_F > 0) \le 0.5$, $\alpha = 0.05$, $S \ge 22$) remains unchanged. | **NONE** |
| **Secondary Hypotheses ($T_1, T_2, T_3$)** | Gated family with step-down Holm-Bonferroni correction remains unchanged. | **NONE** |
| **Fixture Sample & Balance** | $N = 32$ fixtures (Group A: 16 $N_{\text{feas}}=1$; Group B: 16 $6 \le N_{\text{feas}} \le 20$) are frozen in Task 31B and unmodified. | **NONE** |
| **Quantum Parameters** | $p = 1, \gamma = 5\pi/8, \beta = 15\pi/8$, candidate-based one-hot encoding, ring XY mixer remain locked. | **NONE** |
| **Evaluation Cap** | Hard ceiling of exactly 1 evaluation per fixture (32 total evaluations) is preserved. | **NONE** |
| **Hardware Constraints** | 0 real QPU jobs, 0 noise simulations, 0 shot jobs authorized. | **NONE** |

---

## 5. Traceability and Protocol Invariance

- **Original Document:** [`experiments/task31a/resource_budget.md`](resource_budget.md) is preserved byte-for-byte with its original SHA-256 digest (`d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f`).
- **Freeze Manifest:** [`experiments/task31a/freeze_manifest.md`](freeze_manifest.md) remains valid and unaltered with SHA-256 digest (`5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`).
- **Downstream Authority:** Any execution harness for Task 31D must reference this erratum alongside `experiments/task31a/freeze_manifest.md`.
