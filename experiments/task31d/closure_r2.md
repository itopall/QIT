# Task 31D-E2-R2 — Statistical Analysis & Resource Boundary Rework Closure Report

**Status:** `ACCEPTED / CLOSED`
**Execution Class:** `STATISTICAL_REWORK / RESOURCE_BOUNDARIES / NON_CONSUMING_TESTS`
**Date:** 2026-10-15
**PRE_HEAD:** `436da59c77add544fdbea04f41ed330cbd033fbf`
**Governing Findings:** F-03 (Preregistered Statistical Plan Compliance), F-04 (Subprocess Isolation & Resource Boundary Enforcement) from Task 31D-E2-P0 Audit.
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)

---

## 1. Executive Summary

Task 31D-E2-R2 implements full statistical compliance with the frozen Task 31A Statistical Analysis Plan (SAP) and provides fail-closed subprocess isolation and physical resource enforcement, closing audit findings F-03 and F-04.

**Compliance & Zero-Real-Evaluation Guarantees:**
- **F-03 Closed:** Implemented exact Hodges–Lehmann location estimator (pseudomedian) and 95% CI (528 Walsh averages, exact Wilcoxon critical rank $k=160$ for $N=32$), Wilson score 95% CI for success proportion $\theta$, Newcombe–Wilson hybrid-score 95% CI for Risk Difference ($\text{RD} = \hat{\pi}_A - \hat{\pi}_B$), Fisher $z$-transformation 95% CI for Spearman $\rho_s$, and 10,000 resample BCa bootstrap 95% CI for $T_2$ rank-biserial correlation $r_B$ and $T_3$ Spearman $\rho_s$. Configurable random seed defaults to `20261015` and is disclosed as `DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED`.
- **F-04 Closed:** Implemented dedicated subprocess isolation in [`resource_guard.py`](resource_guard.py) with independent process group (`os.setpgrp()`), parent-supervised monotonic wall-clock timeout (30.0s), and real-time physical RSS memory supervision (1024 MiB ceiling) via `/proc/<pid>/statm`. Limit violations trigger immediate process group cleanup (`os.killpg(pid, SIGKILL)`), zero credit refund, zero automatic retry, and permanent SQLite terminal status recording (`TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `WORKER_TERMINATED`, `RESOURCE_MONITOR_ERROR`).
- **Zero Real Quantum Evolutions:** Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy.
- **Production SQLite Database:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
- **Production Tokens & Secrets:** Exactly **0** production authorization tokens or signing secrets created.
- **Historical Ledgers:** Task 29H and Task 30D databases unchanged and verified.
- **Test Suite:** All 64 prior tests retained; 29 new tests added (Tests 65–77 for F-03, Tests 78–93 for F-04); **93/93 PASS**.

---

## 2. Findings Resolution & Evidence References

### Finding F-03: Preregistered Statistical Plan Compliance
- **Defect:** Prior analysis engine only computed point estimators for test statistics ($S$, Odds Ratio, MWU $U$, Spearman $\rho_s$) and lacked required effect sizes and confidence intervals pre-registered in SAP Section 3.
- **Correction:** Implemented complete analytical and bootstrap confidence interval calculations in [`analysis.py`](analysis.py#L40-L450):
  1. **$T_0$ (Sign Test):** Added Wilson score 95% CI for positive rate $\theta$; added Hodges–Lehmann location shift (pseudomedian) with exact Wilcoxon rank order statistics ($M=528, k=160$) for location shift $\Delta P_F$.
  2. **$T_1$ (Fisher Exact):** Added Risk Difference ($\text{RD} = \hat{\pi}_A - \hat{\pi}_B$) where $\pi_A, \pi_B$ are non-positive transfer rates ($\Delta P_F \le 0$) in Group A and Group B, with Newcombe–Wilson hybrid-score 95% CI matching Task 29D canon.
  3. **$T_2$ (Mann-Whitney):** Added Rank-Biserial Correlation ($r_B = 1 - \frac{2U}{n_1 n_2}$) with 10,000 resample Bias-Corrected and Accelerated (BCa) bootstrap 95% CI using stratified group resampling.
  4. **$T_3$ (Spearman):** Added Fisher $z$-transformation 95% CI and 10,000 resample BCa bootstrap 95% CI for Spearman $\rho_s$ using paired resampling.
  5. **Degeneracy Handling:** Degenerate constant data or acceleration singularities fail closed to `status="DEGENERATE_BOOTSTRAP"` with `ci_95=[None, None]` without throwing uncaught exceptions.
  6. **Seed Specification:** Disclosed configurable seed `DEFAULT_BOOTSTRAP_SEED = 20261015` as `DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED`.

### Finding F-04: Subprocess Isolation & Resource Boundary Enforcement
- **Defect:** Real QAOA execution limits (30.0s wall-clock, 1024 MiB peak physical RSS) were not enforced during execution; memory was only recorded post-hoc via `ru_maxrss`.
- **Correction:** Implemented dedicated subprocess isolation and supervisor monitoring in [`resource_guard.py`](resource_guard.py) and terminal lifecycle state recording in [`budget.py`](budget.py#L250-L270,L380-L420):
  1. **Process Group Isolation:** Worker is forked into an independent process group via `os.setpgrp()`.
  2. **Active Real-Time Supervision:** Supervisor loop polls physical RSS in real time from `/proc/<pid>/statm` (page count multiplied by OS page size) against the 1024 MiB (1,073,741,824 bytes) ceiling.
  3. **Monotonic Timeout:** Supervisor measures wall-clock duration via `time.monotonic()` against 30.0s hard cap.
  4. **Process Group Reaping:** Upon timeout or memory breach, supervisor dispatches `SIGKILL` to entire process group (`os.killpg`) and reaps the child (`os.waitpid`) leaving zero zombie or orphaned processes.
  5. **Terminal Failure Durability:** Violations are committed to SQLite ledger under `BEGIN IMMEDIATE` transaction, setting `budget.lifecycle_state` and `reservations.status` to `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `WORKER_TERMINATED`, or `RESOURCE_MONITOR_ERROR`.
  6. **Zero Refund & Zero Retry:** Monotonic lifecycle ensures spent credit cannot be refunded or retried (`TransferBudgetExceeded`).

---

## 3. SAP Compliance Matrix

| Test ID | Hypothesis | Primary Estimand | Effect Size Metric | Confidence Interval Method | Implementation Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **$T_0$** | Sign Test | Positive rate $\theta = \Pr(\Delta P_F > 0)$ | $\hat{\theta} = S / 32$, Sample Median $\Delta P_F$ | Wilson Score $95\%$ CI for $\theta$; Hodges–Lehmann $95\%$ CI for $\Delta P_F$ | **VERIFIED** ([`analysis.py:48,70`](analysis.py#L48)) |
| **$T_1$** | Fisher Exact | Group non-positive rate difference | Risk Difference ($\text{RD} = \hat{\pi}_A - \hat{\pi}_B$) | Newcombe–Wilson hybrid-score $95\%$ CI for RD | **VERIFIED** ([`analysis.py:120`](analysis.py#L120)) |
| **$T_2$** | Mann-Whitney | Continuous enrichment ratio difference | Rank-Biserial Correlation ($r_B = 1 - \frac{2U}{n_1 n_2}$) | 10,000 resample BCa bootstrap $95\%$ CI | **VERIFIED** ([`analysis.py:175`](analysis.py#L175)) |
| **$T_3$** | Spearman | Feasibility density correlation | Spearman rank correlation ($\rho_s$) | Fisher $z$-transformation $95\%$ CI & 10,000 BCa bootstrap $95\%$ CI | **VERIFIED** ([`analysis.py:150,310`](analysis.py#L150)) |

---

## 4. Test & Verification Results

All 93 automated tests in [`test_harness.py`](test_harness.py) pass:

```text
============================== 93 passed in 5.25s ==============================
```

### Coverage Breakdown:
- **Tests 1–20:** Task 31D-I fixture integrity, QUBO verification, and budget caps.
- **Tests 21–44:** Task 31D-E1 monotonic lifecycle, crash durability, authorization checks.
- **Tests 45–64:** Task 31D-E2-R1 execution boundary and capability security defenses.
- **Tests 65–77:** Task 31D-E2-R2 F-03 statistical inference and confidence interval tests:
  - `test_65`: Hodges–Lehmann known small example.
  - `test_66`: Hodges–Lehmann boundary, repetition, and exact $N=32$ Wilcoxon rank $k=160$.
  - `test_67`: Wilson score 95% CI known reference and analytical formula.
  - `test_68`: Wilson score $S=0$ and $S=32$ boundary conditions.
  - `test_69`: Newcombe–Wilson hybrid-score difference CI vs Task 29D canon.
  - `test_70`: Risk difference group direction in $T_1$ ($\pi_A - \pi_B$).
  - `test_71`: BCa bootstrap deterministic seed reproducibility.
  - `test_72`: BCa bootstrap known reference coverage.
  - `test_73`: Degenerate bootstrap safe error handling without crashing.
  - `test_74`: Confidence interval report schema completeness.
  - `test_75`: Primary sign test decision boundary $S=21$ vs $S=22$ regression.
  - `test_76`: Secondary $T_1/T_2/T_3$ Holm-Bonferroni ordering and Gate-2 gating.
  - `test_77`: Missing data shortfall confirmatory revocation regression.
- **Tests 78–93:** Task 31D-E2-R2 F-04 resource limit and subprocess isolation tests:
  - `test_78`: Mock worker terminated on wall-clock timeout.
  - `test_79`: Zero orphan or zombie processes remaining after timeout.
  - `test_80`: Timeout failure consumes credit permanently without refund.
  - `test_81`: No retry permitted after timeout failure.
  - `test_82`: Mock worker terminated on physical RSS memory limit violation.
  - `test_83`: Memory limit violation terminal status recorded in SQLite.
  - `test_84`: Worker abnormal exit handled and recorded as `WORKER_TERMINATED`.
  - `test_85`: Resource monitor error handling and status recording.
  - `test_86`: Normal compliant mock worker success path and result persistence.
  - `test_87`: Worker requires verified capability before quantum evolution.
  - `test_88`: Mock capability cannot unlock real production QAOA.
  - `test_89`: Concurrent claim race serialization regression.
  - `test_90`: JSON export fidelity from authoritative SQLite store.
  - `test_91`: Production SQLite database absence check.
  - `test_92`: Historical Task 29H and 30D checksum invariance.
  - `test_93`: Zero real QAOA evaluations verification.

---

## 5. Security & Invariant Checksums

| Invariant Property | Required Value | Observed Value | Status |
| :--- | :--- | :--- | :--- |
| Task 29H Ledger SHA-256 | `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` | `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` | **MATCH** |
| Task 30D Ledger SHA-256 | `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` | `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` | **MATCH** |
| Task 31D Production SQLite | Does NOT exist | Does NOT exist | **PASS** |
| Production Authorization Tokens | 0 | 0 | **PASS** |
| Real QAOA / Statevector Invocations | 0 | 0 | **PASS** |

---

## 6. Open Limitations (F-05)

- **F-05 Classical Backtracking Oracle Scale:** The combinatorial backtracking solver in `oracle()` is validated on the 32 Task 31B fixtures ($n \le 18$ qubits, $|\mathcal{S}_{\text{one-hot}}| \le 720$). Larger instances ($n > 18$) would require integer programming or SAT oracles.

---

## 7. Next Gate

**`TASK31D_E2_FINAL_READ_ONLY_AUDIT_REQUIRES_HUMAN_AUTHORIZATION`**

All four audit findings (F-01, F-02, F-03, F-04) are completely resolved, tested, and validated. Real QAOA execution remains strictly unauthorized. Production execution of Task 31D-E2 requires separate explicit human authorization.
