# Task 31C — Controlled Classical Benchmark Closure Report

**Status:** `ACCEPTED / CLOSED`  
**Evidence Class:** `CLASSICAL_EXACT / CLASSICAL_EMPIRICAL`  
**Date:** 2026-10-15  
**Final Verdict:** `PASS` (32/32 Fixtures Benchmarked & Validated)

---

## 1. Governing Protocol & Dataset Provenance

- **Governing Protocol:** `experiments/task31a/preregistration.md` (Version `v1.0.0-task31a-canonical`)
- **Protocol Manifest:** `experiments/task31a/freeze_manifest.md` (SHA-256: `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`)
- **Fixture Dataset:** `fixtures/task31b/sha256.json` (SHA-256: `340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7`)
- **Scope:** Exactly the 32 frozen synthetic fixtures (`fixture_01`–`fixture_32`). No fixtures modified or added.
- **Zero QAOA Rule:** Zero quantum circuit evaluations, statevector simulations, or angle tunings executed.

---

## 2. Solver Performance and Classical Verification

1. **CP-SAT (`ortools 9.15.6755`):**
   - Solved: **32 / 32** instances (100%).
   - Mean wall-clock time: **0.88 ms** (min: 0.49 ms, max: 2.35 ms).
   - Solution Semantics: Pure feasibility satisfaction ($C_{\max} \le T$). Status `OPTIMAL` proves exact constraint satisfaction, not a makespan minimality proof.
   - Independent Oracle Validation: 32/32 verified with 0 errors.
2. **DFS Backtracking Search:**
   - Solved: **32 / 32** instances (100%).
   - Mean wall-clock time: **0.015 ms** (min: 0.009 ms, max: 0.038 ms).
   - Search Complexity: 4 to 12 recursive nodes explored across all 32 instances.
   - Independent Oracle Validation: 32/32 verified with 0 errors.
3. **Greedy Heuristic (Earliest-Finish Single-Pass):**
   - Solved: **15 / 32** instances (Group A: 2/16; Group B: 13/16).
   - Unsolved: **17 / 32** instances (All 17 failures preserved without censorship).
   - Mean wall-clock time: **0.007 ms**.
   - Independent Oracle Validation: All 15 solved instances verified with 0 errors.
4. **Randomized Search ($K=4096, R=10$):**
   - Total Draws: **1,310,720 draws** (40,960 draws per fixture).
   - Failed Repeats: **0 / 320 repeats** ($R_{\text{fail}} = 0$).
   - Statistical Match: Observed mean $\bar{P}_{\text{feas}}$ aligns with exact theoretical combinatorial baseline $P_{\text{uniform}}$. In 30/32 fixtures, the Student's t 95% confidence interval contains $P_{\text{uniform}}$, with the remaining 2 reflecting standard Monte Carlo variance ($\alpha = 0.05$).
   - Total Wall-Clock Execution Time: **9.37 seconds**.

---

## 3. Scientific Limitations & Classical Baselines

- **Deterministic Solvers Outperform Sampling:** Both CP-SAT and DFS solve all 32 synthetic instances deterministically in under 2.5 milliseconds.
- **No Practical Quantum Speedup in this Regime:** At the tested problem scale ($n \le 18$), classical solvers easily outperform any simulated or sampling-based approach in execution speed and solution certainty.
- **Evidence Class Separation:** CP-SAT and DFS provide `CLASSICAL_EXACT` evidence. Randomized Search provides `CLASSICAL_EMPIRICAL` evidence. No quantum claims are made.

---

## 4. Next Gate Constraint

- **Task 31C Status:** `ACCEPTED / CLOSED — CONTROLLED CLASSICAL BENCHMARK COMPLETED`.
- **Downstream Authorization:** Task 31D (Controlled Ideal QAOA Transfer Experiment) is **NOT AUTHORIZED**. Execution requires formal human review and approval.
