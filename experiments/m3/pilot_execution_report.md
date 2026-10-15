# Milestone M3 / Task 1B Pilot — Aer Simulation Execution Report

**Document Type:** Formal Controlled Pilot Execution & Scientific Audit Report  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Task:** `Task 1B Pilot — Limited Local Aer Shot Simulation Execution`  
**Gate:** `G-M3-1B-PILOT / SIMULATION_EXECUTION`  
**Execution Authority:** `HUMAN_APPROVED — LIMITED LOCAL AER PILOT`  
**Role:** Codex — Controlled Experiment Executor  
**Execution Timestamp:** `2026-10-15T20:27:30+03:00`  
**Canonical Git Baseline:** `246516eb2fea76327399704777464ff56c148c11`  

---

## 1. VERDICT

### **`PASS`**

Under explicit human authorization for Gate `G-M3-1B-PILOT`, the limited local Qiskit Aer finite-shot simulation pilot was executed successfully across all 6 pre-registered runs under kernel-enforced cgroup v2 resource guards.

- **Runs Executed:** Exactly **6 / 6** runs completed cleanly (0 errors, 0 retries).
- **Total Shots Used:** Exactly **13,056 / 13,056** shots allocated and accounted for.
- **Shot Accounting Integrity:** **100.0%** across all runs (`feasible + infeasible_onehot + leakage == K`).
- **Subspace Leakage:** Exactly **0** leakage shots observed across all 13,056 shots (100% one-hot subspace preservation by XY ring mixer).
- **Wilson 95% Confidence Coverage:** **6 / 6 (100.0%)** empirical Wilson score intervals cover the Task 31D ideal statevector probability $P_F$.
- **Resource Discipline:**
  - Total campaign runtime: **0.630 seconds** (Watchdog ceiling $\le 180.0\text{ s}$, **285× margin**).
  - Maximum per-run runtime: **0.151 seconds** (Per-run ceiling $\le 30.0\text{ s}$, **198× margin**).
  - Peak physical RSS across runs: **90,276 KiB** (~**88.16 MiB**, cgroup v2 ceiling $\le 1,024\text{ MiB}$, **11.6× margin**).
- **Fail-Closed Security:** Simulation authorization was exercised exclusively inside guarded subprocesses with explicit token check; default invocation behavior remains simulation-free and locked (`SIMULATION_NOT_AUTHORIZED`).
- **Repository Hygiene:** Exactly 0 git commits, 0 pushes, 0 remote API calls, zero modifications to protected historical ledgers.

---

## 2. CANONICAL INTEGRITY

All prerequisite integrity checks passed byte-for-byte prior to and throughout execution:

| Verification Item | Expected Canonical Value | Observed Value | Status |
| :--- | :--- | :--- | :---: |
| **Git HEAD** | `246516eb2fea76327399704777464ff56c148c11` | `246516eb2fea76327399704777464ff56c148c11` | **MATCH** |
| **Git Branch** | `main` | `main` | **MATCH** |
| **Task 31D Results SHA-256** | `207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470` | `207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470` | **MATCH** |
| **Task 31B Manifest** | `fixtures/task31b/sha256.json` | All 32 entries validated | **PASS** |
| **fixture_05 Canonical SHA-256** | `8ee3e69d9e0bf2373f6e18ffe666d0af6ab1c3bad4bccb81e32bade58ccfe41b` | `8ee3e69d9e0bf2373f6e18ffe666d0af6ab1c3bad4bccb81e32bade58ccfe41b` | **MATCH** |
| **fixture_18 Canonical SHA-256** | `d4c0973126cce673dbc4120f9bea9cf4888b924f558d587959f8652893418c2b` | `d4c0973126cce673dbc4120f9bea9cf4888b924f558d587959f8652893418c2b` | **MATCH** |
| **fixture_29 Canonical SHA-256** | `80410bd3bf6d1b517af45853729aac8989358e784b8c69ccb402d198635abe85` | `80410bd3bf6d1b517af45853729aac8989358e784b8c69ccb402d198635abe85` | **MATCH** |
| **Algorithm Parameter: $p$** | $1$ | $1$ | **MATCH** |
| **Algorithm Parameter: $\gamma$** | $5\pi/8 \approx 1.9634954084936207$ | $5\pi/8$ | **MATCH** |
| **Algorithm Parameter: $\beta$** | $15\pi/8 \approx 5.890486225480862$ | $15\pi/8$ | **MATCH** |
| **Qiskit Core Version** | `2.5.2` | `2.5.2` | **VERIFIED** |
| **Qiskit Aer Version** | `0.17.2` | `0.17.2` | **VERIFIED** |
| **Python Runtime** | `3.10.12` | `3.10.12` | **VERIFIED** |
| **Host OS & Kernel** | Linux `6.8.0-138-generic x86_64` | Linux `6.8.0-138-generic x86_64` | **VERIFIED** |

Protected historical databases and authorizations were strictly untouched:
- [`experiments/task29h/budget.sqlite3`](../../experiments/task29h/budget.sqlite3) (UNTOUCHED)
- [`experiments/task30d/budget.sqlite3`](../../experiments/task30d/budget.sqlite3) (UNTOUCHED)
- [`experiments/task31d/authorization.json`](../../experiments/task31d/authorization.json) (UNTOUCHED)
- [`experiments/task31d/budget.sqlite3`](../../experiments/task31d/budget.sqlite3) (UNTOUCHED)

---

## 3. AUTHORIZATION AND BUDGET

Execution was performed under strictly controlled authorization bounds:

- **Formal Gate:** `G-M3-1B-PILOT / SIMULATION_EXECUTION`
- **Authorized Capability Token:** `G-M3-1B-PILOT:HUMAN_APPROVED_20261015`
- **Authorized Scope:** Exactly 3 fixtures (`fixture_05`, `fixture_18`, `fixture_29`) $\times$ 2 shot budgets ($256, 4096$) $\times$ 1 repeat ($r=0$) = **6 runs**.
- **Shot Budget Hard Ceiling:** **13,056 shots**.
- **Actual Consumed Budget:** **6 runs executed, 13,056 shots consumed (100.0%)**.
- **Retry Policy:** Zero retries permitted; zero retries attempted.
- **Fail-Closed Verification:** Default invocation without explicit flags and matching token was verified to fail closed with `SIMULATION_NOT_AUTHORIZED`.

---

## 4. RUN-BY-RUN RESULTS

Every bitstring was decoded and independently verified using the external classical oracle ([`scripts/task28a_pilot_oracle.py`](../../scripts/task28a_pilot_oracle.py)):

| Run | Fixture | Slot | Qubits ($n$) | Budget ($K$) | Seed | Feasible ($S_F$) | Infeasible ($S_{\text{inf}}$) | Leakage ($S_L$) | Observed $\hat{P}_F$ | Wilson 95% CI | Task 31D Ideal $P_F$ | $\Delta (\hat{P}_F - P_F^{\text{ideal}})$ | Covers Ideal? | Conservation Check | Wall Time | Peak RSS |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **P1** | `fixture_05` | 5 | 7 | 256 | 20311815 | 31 | 225 | 0 | **0.121094** | [0.086635, 0.166756] | 0.133550 | -0.012456 | **YES** | $31 + 225 + 0 = 256$ | 0.086s | 76.95 MiB |
| **P2** | `fixture_05` | 5 | 7 | 4096 | 20312215 | 516 | 3580 | 0 | **0.125977** | [0.116164, 0.136490] | 0.133550 | -0.007573 | **YES** | $516 + 3580 + 0 = 4096$ | 0.056s | 76.77 MiB |
| **P3** | `fixture_18` | 18 | 12 | 256 | 20441815 | 39 | 217 | 0 | **0.152344** | [0.113489, 0.201478] | 0.200314 | -0.047970 | **YES** | $39 + 217 + 0 = 256$ | 0.041s | 77.58 MiB |
| **P4** | `fixture_18` | 18 | 12 | 4096 | 20442215 | 815 | 3281 | 0 | **0.198975** | [0.187033, 0.211480] | 0.200314 | -0.001339 | **YES** | $815 + 3281 + 0 = 4096$ | 0.058s | 78.06 MiB |
| **P5** | `fixture_29` | 29 | 18 | 256 | 20551815 | 62 | 194 | 0 | **0.242188** | [0.193770, 0.298228] | 0.222425 | +0.019763 | **YES** | $62 + 194 + 0 = 256$ | 0.151s | 89.59 MiB |
| **P6** | `fixture_29` | 29 | 18 | 4096 | 20552215 | 909 | 3187 | 0 | **0.221924** | [0.209462, 0.234907] | 0.222425 | -0.000501 | **YES** | $909 + 3187 + 0 = 4096$ | 0.140s | 90.28 MiB |

---

## 5. SCIENTIFIC COMPARISON

### 5.1 Finite-Shot Frequency vs. Ideal Statevector Reference
1. **Convergence Under Sample Scaling ($K=256 \to K=4096$):**
   - At $K=256$, binomial sampling variance generates typical sample fluctuations around the true statevector mean:
     - `fixture_05`: $\hat{P}_F = 0.1211$ vs ideal $0.1335$ ($\Delta = -0.0125$)
     - `fixture_18`: $\hat{P}_F = 0.1523$ vs ideal $0.2003$ ($\Delta = -0.0480$)
     - `fixture_29`: $\hat{P}_F = 0.2422$ vs ideal $0.2224$ ($\Delta = +0.0198$)
   - At $K=4096$, the sample estimates converge sharply to the ideal probabilities:
     - `fixture_05`: $\hat{P}_F = 0.1260$ vs ideal $0.1335$ ($\Delta = -0.0076$)
     - `fixture_18`: $\hat{P}_F = 0.1990$ vs ideal $0.2003$ ($\Delta = -0.0013$)
     - `fixture_29`: $\hat{P}_F = 0.2219$ vs ideal $0.2224$ ($\Delta = -0.0005$)
2. **Wilson 95% Score Coverage:**
   - In all 6 runs (**100.0%**), the Wilson 95% confidence interval strictly encloses the frozen Task 31D ideal probability $P_F^{\text{ideal}}$.
   - This provides empirical proof that the observed sample frequencies are fully consistent with independent identically distributed (i.i.d.) draws from the Task 31D statevector distribution.
3. **Statistical Fluctuation vs. Systematic Drift:**
   - The negative discrepancy at $K=256$ on `fixture_18` ($\Delta = -0.0480$) is within the 95% Wilson confidence band ($[0.1135, 0.2015]$). It must not be misinterpreted as algorithmic degradation or implementation bias; it is an expected finite-sample draw from $\text{Binomial}(256, 0.200314)$ where the 2.5th percentile is approximately $0.1523$.
4. **Zero Subspace Leakage:**
   - Out of 13,056 sampled bitstrings across 7-, 12-, and 18-qubit circuits, exactly **0 leakage shots** occurred. Every measured bitstring belonged to the valid one-hot candidate subspace ($|\mathcal{S}_{\text{one-hot}}|$).
5. **Statevector Verification Status:**
   - Raw $2^n$ statevector amplitudes were not dumped to disk during this shot simulation campaign to respect disk bounds; therefore, statevector equivalence is formally documented as **`NOT_VERIFIED`** in accordance with project reporting rules.

---

## 6. RESOURCE TELEMETRY

All executions were performed under active Linux cgroup v2 control and dedicated process-group supervisors:

- **Host cgroup v2 Environment:** Mounted at `/sys/fs/cgroup`; delegated user controller active at `user.slice/user-1000.slice/user@1000.service/app.slice`.
- **Subprocess Isolation:** Each run was dispatched in a separate process group via `os.setpgrp()`.
- **Startup Barrier:** Supervisor and worker synchronized via pipe barrier prior to circuit evaluation.
- **Physical Memory Ceiling:** Configured via dedicated worker cgroup `memory.max = 1073741824` (1 GiB) and verified in real time.
- **Monitored Metrics:**
  - Individual run wall-clock ceiling: $30.0\text{ s}$ | Max observed: **0.151 s** (**198× below limit**).
  - Campaign watchdog ceiling: $180.0\text{ s}$ | Total campaign wall-clock: **0.630 s** (**285× below limit**).
  - Physical RSS ceiling: $1,024\text{ MiB}$ | Max observed peak RSS: **90,276 KiB** (~**88.16 MiB**, **11.6× below limit**).
  - Cgroup OOM kills: **0**.
  - Worker exit codes: **0 across all runs**.
  - Orphaned or zombie processes: **0**.

---

## 7. FAILURES AND SCIENTIFIC LIMITATIONS

1. **Pilot Scope Sizing:**  
   This pilot evaluated only 3 fixtures across 2 budgets with $r=0$. It is an implementation and infrastructure validation pilot, **not a confirmatory cross-family study**.
2. **Single-Seed Variance:**  
   Because each budget was executed with a single deterministic seed ($r=0$), empirical multi-seed standard error or replication variance cannot be inferred from this pilot alone. Full multi-seed variance requires the formal $R=10$ campaign under Gate `G-M3-1B`.
3. **Simulation vs. Physical Realism:**  
   These runs represent ideal Aer simulation without physical device noise (coherence times $T_1, T_2$, gate errors, readout errors, or thermal relaxation). These results cannot be cited as evidence of physical QPU performance (deferred to Track 2 and Track 5).
4. **No Quantum Advantage Claim:**  
   Consistent with M1, M2, and Task 31, classical solvers solve these instances deterministically in sub-millisecond runtimes (CP-SAT $\le 2.35\text{ ms}$, DFS $\le 0.038\text{ ms}$). Observing feasible QAOA shots does not constitute quantum advantage or algorithmic superiority.

---

## 8. FILES CREATED OR MODIFIED

| File Path | Action | Description |
| :--- | :---: | :--- |
| [`experiments/m3/pilot_track1_shots.py`](pilot_track1_shots.py) | **MODIFIED** | Added gated execution support with explicit authorization token check; unrolled high-level control gates (`circuit.decompose()`) for native Aer assembly; preserved fail-closed default. |
| [`experiments/m3/pilot_telemetry.json`](pilot_telemetry.json) | **CREATED** | Complete machine-readable execution telemetry (wall time, peak RSS, exit code, cgroup status, digests) across 6 runs. |
| [`experiments/m3/pilot_shot_results.json`](pilot_shot_results.json) | **CREATED** | Full 6-run shot accounting, measurement counts histogram, feasible/infeasible/leakage partitioning, and Wilson CI comparisons. |
| [`experiments/m3/pilot_execution_report.md`](pilot_execution_report.md) | **CREATED** | Formal Task 1B Pilot closure and scientific findings report (this document). |

Protected ledger files remained strictly unopened and uncommitted:
- `experiments/task29h/budget.sqlite3`
- `experiments/task30d/budget.sqlite3`
- `experiments/task31d/authorization.json`
- `experiments/task31d/budget.sqlite3`

---

## 9. GIT STATUS

```text
On branch main
Your branch is up to date with 'origin/main'.

Untracked files:
  (use "git add <file>..." to include in what will be committed)
	docs/m3/
	experiments/m3/
	experiments/task29h/budget.sqlite3
	experiments/task30d/budget.sqlite3
	experiments/task31d/authorization.json
	experiments/task31d/budget.sqlite3

nothing added to commit but untracked files present (use "git add" to track)
HEAD: 246516eb2fea76327399704777464ff56c148c11
```

- Exactly **0** commits made.
- Exactly **0** remote pushes made.
- Exactly **0** protected files staged or modified.
- Worktree matches canonical HEAD `246516eb2fea76327399704777464ff56c148c11`.

---

## 10. NEXT GATE RECOMMENDATION

### **`G-M3-1B-PILOT / COMPLETED — AWAITING_HUMAN_AUDITOR_REVIEW`**

Task 1B Pilot execution has achieved a definitive **`PASS`**. In accordance with M3 governance:
1. **Execution Halts Immediately:** No unauthorized runs, no additional fixtures, no angle sweeps, and no Track 2–6 experiments have been or will be initiated.
2. **Simulation Lock Restored:** Default invocation of `pilot_track1_shots.py` remains strictly simulation-free and locked.
3. **Recommendation for Gate G-M3-1B:** Submit `pilot_execution_report.md`, `pilot_telemetry.json`, and `pilot_shot_results.json` to the Human Operator and Research Auditor for review. Upon formal sign-off, Gate `G-M3-1B` may be considered for the complete 32-fixture finite-shot sampling campaign.
