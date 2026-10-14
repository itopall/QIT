# QIT — Task 31A: Resource and Experiment Budget Specification

**Protocol Version:** `v1.0.0-task31a-canonical`  
**Document Type:** Computational Resource Contract  
**Creation Date:** 2026-10-15  
**Canonical Status:** `PROTOCOL_FROZEN / NOT_EXECUTED`  
**Companion Documents:** [`preregistration.md`](preregistration.md), [`statistical_analysis_plan.md`](statistical_analysis_plan.md), [`fixture_design.md`](fixture_design.md)

---

## 1. Principle of Separate Budgeting

In order to avoid conflating hard engineering timeouts (safety caps) with actual anticipated runtimes, this resource contract explicitly decouples:
1. **Methodological Upper Ceilings (Hard Limits):** Absolute timeout and retry limits enforced to guarantee termination.
2. **Realistic Estimated Runtimes (Expected Execution):** Anticipated CPU wall-clock durations based on empirical measurements from Task 30C and Task 30D.

---

## 2. Resource Budget Breakdown

| Phase / Component | Target Scope | Methodological Hard Ceiling | Realistic Estimated Runtime | Memory Limit (Max RSS) | Enforcement Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Fixture Generation** | 32 slots $\times \le 500$ attempts (Max 16,000 attempts) | 300.0 s wall-clock overall | $\approx 15 - 35\text{ s}$ total | $\le 512\text{ MiB}$ | Python generator timeout supervisor; audit log verification |
| **2. CP-SAT Solver** | 32 fixtures $\times 1$ run | $10.0\text{ s}$ / fixture (Total $320\text{ s}$ ceiling) | $\approx 1 - 3\text{ ms}$ / fixture (Total $\approx 0.1\text{ s}$) | $\le 512\text{ MiB}$ | `solver.parameters.max_time_in_seconds = 10.0` |
| **3. DFS Backtracking** | 32 fixtures $\times 1$ run | $5.0\text{ s}$ / fixture (Total $160\text{ s}$ ceiling) | $\approx 0.02 - 0.08\text{ ms}$ / fixture (Total $< 0.01\text{ s}$) | $\le 256\text{ MiB}$ | Recursive depth and time guard |
| **4. Greedy Heuristic** | 32 fixtures $\times 1$ run | $5.0\text{ s}$ / fixture (Total $160\text{ s}$ ceiling) | $\approx 0.01\text{ ms}$ / fixture (Total $< 0.01\text{ s}$) | $\le 256\text{ MiB}$ | Iterative selection guard |
| **5. Randomized Search** | 32 fixtures $\times 10$ repeats $\times 4096$ draws ($1.310.720$ draws) | $30.0\text{ s}$ / fixture (Total $960\text{ s}$ ceiling) | $\approx 0.30\text{ s}$ / fixture (Total $\approx 9.6\text{ s}$) | $\le 512\text{ MiB}$ | Process-isolated sampling supervisor |
| **6. QAOA Statevector** | 32 fixtures $\times 1$ evaluation ($p=1$) | $30.0\text{ s}$ / fixture (Total $960\text{ s}$ ceiling) | $\approx 0.002 - 0.25\text{ s}$ / fixture (Total $\approx 3.5\text{ s}$) | $\le 1024\text{ MiB}$ | Fail-closed SQLite budget guard |
| **TOTALS** | Full Task 31 Campaign | **$\approx 2700\text{ s}$ ($\approx 45\text{ min}$ ceiling)** | **$\le 60\text{ s}$ ($< 1\text{ min}$ expected)** | **$\le 1024\text{ MiB}$** | Linux `RUSAGE_SELF` memory enforcement |

---

## 3. Fail-Closed SQLite Budget Guard Architecture

- **Dedicated Database File:** `experiments/task31b/budget.sqlite3`.
- **Pre-Execution Reservation:** Before evaluating QAOA for fixture `fixture_XX`, the process must execute an atomic transaction reserving exactly 1 evaluation credit.
- **Fail-Closed Semantics:** If the credit cannot be reserved (e.g. quota already exhausted or file locked), the execution must abort immediately with `BUDGET_EXHAUSTED`.
- **Zero Retries / Zero Probes:** Maximum 1 reservation per fixture is strictly enforced ($32/32$ total). No retries, test probes, or angle sweeps are permitted.
- **Historical Isolation:**
  - `experiments/task29h/budget.sqlite3` ($2/2$ completed) and `experiments/task30d/budget.sqlite3` ($10/10$ completed) remain read-only and untouchable.
- **No SQLite File in Task 31A:** Task 31A creates **ZERO** database files. `budget.sqlite3` will only be initialized upon authorized Task 31B startup.

---

## 4. Hardware and Evidence Class Constraints

- **Evidence Class:** `IDEAL_STATEVECTOR` only.
- **Physical Hardware (`REAL_QPU`):** **ZERO (0) seconds / ZERO (0) jobs**. Real QPU execution is NOT authorized.
- **Noise Simulation (`NOISE_MODEL`):** **ZERO (0) jobs**. No noisy aer simulation is authorized.
- **Shot-Based Sampling (`IDEAL_SHOTS`):** **ZERO (0) jobs**. No shot simulation is authorized.
