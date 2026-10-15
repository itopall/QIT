# Milestone M3 — Resource Budget & Execution Ceilings Proposal

**Document Type:** Formal Resource Budget Specification & Execution Limits Proposal  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Status:** `DRAFT_READY_FOR_REVIEW`  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md)  
**Starting Gate:** `M3_CHARTER_APPROVAL_PENDING`  
**Approval Authority:** Human Operator (Budget Authority) and ChatGPT Research Auditor

---

## 1. Task 0 Execution Accounting (Strict Verification)

In accordance with Section G of the Task 0 Charter Mandate, all computational and external resource expenditures for Task 0 are strictly zero:

| Resource Dimension | Authorized Limit in Task 0 | Actual Task 0 Expenditure | Accounting Status |
| :--- | :---: | :---: | :---: |
| **New Quantum Evaluations (Statevector)** | 0 | 0 | **VERIFIED ZERO** |
| **New Projective Shot Samples** | 0 | 0 | **VERIFIED ZERO** |
| **Classical Benchmark Executions** | 0 | 0 | **VERIFIED ZERO** |
| **Physical QPU Hardware Usage (ibm_fez / Heron)** | 0 | 0 | **VERIFIED ZERO** |
| **Paid / Cloud Services** | $0.00 | $0.00 | **VERIFIED ZERO** |
| **Production SQLite Ledger Modifications** | 0 writes | 0 writes | **VERIFIED ZERO** |
| **Git Remote Mutations (Push / Fetch / Pull)** | 0 | 0 | **VERIFIED ZERO** |

Task 0 operated exclusively as a documentation and scientific planning activity. Zero evaluation credits were allocated, requested, or consumed.

---

## 2. Proposed Future Execution Envelopes (`PROPOSED / APPROVAL_REQUIRED`)

All execution parameters below are **proposals awaiting formal human approval** under their respective decision gates. None of these limits are authorized or committed until the designated gate is formally unlocked by the Human Operator.

```mermaid
flowchart TD
    subgraph Phase 1A: Track 1 Analytic Path
        A1["Gate G-M3-1A: Zero Simulation / Pure Algebraic Transform"]
    end
    subgraph Phase 1B: Track 1 Optional Shot Path
        A2["Gate G-M3-1B: Aer Shot Simulation (32 Fixtures x 10 Seeds)"]
    end
    subgraph Phase 4: Track 4 Classical Benchmark Re-Profiling
        A3["Gate G-M3-4B: Standardized Instrumentation (CP-SAT, DFS, Heuristics)"]
    end

    A1 -->|Approval Required| E1["CPU: <= 30 s (Exp < 5 s) | RAM: 512 MiB | Cost: $0"]
    A2 -->|Approval Required| E2["CPU: ~30 min | RAM: 1024 MiB | Shots: 960 runs | Cost: $0"]
    A3 -->|Approval Required| E3["CPU: ~15 min | RAM: 1024 MiB | 32 Fixtures | Cost: $0"]
```

### 2.1 Phase 1A: Track 1 Purely Analytical Evaluation
- **Governing Gate:** `G-M3-1A (Analytic Authorization)`
- **Nature of Work:** Pure algebraic calculation of binomial and geometric formulas directly from frozen Task 31D JSON export (`experiments/task31d/transfer_results.json`). Zero quantum circuit simulation.

| Parameter | Proposed Value | Status |
| :--- | :--- | :---: |
| **CPU Allocation** | 1 Core (Local host) | `PROPOSED / APPROVAL_REQUIRED` |
| **Wall-Clock / CPU Runtime Ceiling** | Monotonic $\le 30.0$ seconds (Expected $< 5.0\text{ s}$) | `PROPOSED / APPROVAL_REQUIRED` |
| **RAM Ceiling** | $512\text{ MiB}$ physical RSS | `PROPOSED / APPROVAL_REQUIRED` |
| **New Quantum Evaluations** | **0** (Reuses frozen Task 31D $P_F$ scalars) | `PROPOSED / APPROVAL_REQUIRED` |
| **Shot Counts** | Evaluates formulas at $K \in \{256, 1024, 4096\}$ algebraically | `PROPOSED / APPROVAL_REQUIRED` |
| **Ledger Requirement** | Lightweight validation ledger or atomic JSON export | `PROPOSED / APPROVAL_REQUIRED` |
| **Estimated Financial Cost** | **$0.00** | `PROPOSED / APPROVAL_REQUIRED` |

> [!WARNING]
> **Strictly Proposed Limit:** The runtime ceiling of $\le 30.0$ seconds (expected $< 5.0$ seconds) is a prospective proposal awaiting Gate G-M3-1A review. Gate G-M3-1A is currently locked, and Task 0 provides strictly zero execution authorization.

---

### 2.2 Phase 1B: Track 1 Empirical Shot Simulation (Optional / Gated)
- **Governing Gate:** `G-M3-1B (Shot Execution Authorization)`
- **Nature of Work:** Classical Aer shot simulation to measure empirical sampling variance across $R = 10$ seeds.

| Parameter | Proposed Value | Status |
| :--- | :--- | :---: |
| **Simulation Backend** | Qiskit Aer `AerSimulator(method='statevector')` with sampling | `PROPOSED / APPROVAL_REQUIRED` |
| **Target Fixtures** | 32 Task 31B fixtures ($n \le 18$ logical qubits) | `PROPOSED / APPROVAL_REQUIRED` |
| **Shot Budgets ($K$)** | $K \in \{256, 1024, 4096\}$ shots | `PROPOSED / APPROVAL_REQUIRED` |
| **Independent Repeats ($R$)** | $R = 10$ independent pseudo-random seeds per fixture/budget | `PROPOSED / APPROVAL_REQUIRED` |
| **Total Simulation Runs** | $32 \text{ fixtures} \times 3 \text{ budgets} \times 10 \text{ seeds} = \mathbf{960 \text{ runs}}$ | `PROPOSED / APPROVAL_REQUIRED` |
| **Per-Run Timeout** | $30.0\text{ seconds}$ hard wall-clock timeout | `PROPOSED / APPROVAL_REQUIRED` |
| **Campaign Watchdog Ceiling** | $900.0\text{ seconds}$ ($15.0\text{ minutes}$) hard wall-clock watchdog ceiling | `PROPOSED / APPROVAL_REQUIRED` |
| **RAM Ceiling** | Linux cgroup v2 hard ceiling: $1024\text{ MiB}$ physical RSS | `PROPOSED / APPROVAL_REQUIRED` |
| **PRNG Seed Scheme** | Deterministic: $\text{Seed}(\text{slot}, K, r) = 20261015 + 10000 \cdot \text{slot} + 100 \cdot \text{round}(\log_2(K)) + r$ | `PROPOSED / APPROVAL_REQUIRED` |
| **Projected Wall-Clock Time** | `EMPIRICAL_PROJECTION_ESTIMATE`: ~150 seconds (~2.5 minutes single-thread CPU; ~96s compute + ~48s process launch) based on pilot telemetry; bounded by 900s watchdog (6.0× safety margin) | `PROPOSED / APPROVAL_REQUIRED` |
| **Estimated Financial Cost** | **$0.00** (Local classical computation) | `PROPOSED / APPROVAL_REQUIRED` |

---

### 2.3 Phase 4: Track 4 Classical Benchmark Re-Profiling & Transpiled Cost Extraction
- **Governing Gate:** `G-M3-4B (Benchmark Execution Authorization)`
- **Nature of Work:** Re-profiling CP-SAT, DFS, Greedy, and Randomized Search with full 7-stage cost instrumentation and static Qiskit transpilation to Heron heavy-hex topology.

| Parameter | Proposed Value | Status |
| :--- | :--- | :---: |
| **Classical Solvers** | CP-SAT (`ortools 9.15`), DFS, Greedy, Randomized Search | `PROPOSED / APPROVAL_REQUIRED` |
| **Target Fixtures** | 32 Task 31B fixtures | `PROPOSED / APPROVAL_REQUIRED` |
| **CPU Pinning** | Single-core isolated execution (BLAS threads fixed to 1) | `PROPOSED / APPROVAL_REQUIRED` |
| **Per-Instance Timeout** | $30.0\text{ seconds}$ hard wall-clock timeout | `PROPOSED / APPROVAL_REQUIRED` |
| **RAM Ceiling** | $1024\text{ MiB}$ physical RSS per child process | `PROPOSED / APPROVAL_REQUIRED` |
| **Instrumentation Overhead** | Monotonic nanosecond timing (`time.perf_counter_ns()`) + `/proc/self/statm` RSS | `PROPOSED / APPROVAL_REQUIRED` |
| **Transpilation Target** | Static IBM Heron r2 heavy-hex coupling map (Zero QPU execution) | `PROPOSED / APPROVAL_REQUIRED` |
| **Estimated Total CPU Time** | Approximately $10\text{ to }15\text{ minutes}$ | `PROPOSED / APPROVAL_REQUIRED` |
| **Estimated Financial Cost** | **$0.00** | `PROPOSED / APPROVAL_REQUIRED` |

---

## 3. Deferred Research Tracks (Tracks 2, 3, 5, 6) Budget Status

All candidate research tracks beyond Tracks 1 and 4 are formally classified as **`UNAUTHORIZED / SCOPING_PENDING`**. No budget is granted or reserved.

| Track | Evidence Class | Estimated Computational Demands | Gating Prerequisite | Budget Allocation Status |
| :--- | :--- | :--- | :--- | :---: |
| **Track 2: Noise Sensitivity** | `NOISE_MODEL` | Heavy CPU density matrix / MPS simulation ($\sim 16\text{--}32\text{ GiB RAM}$) | Completion of Tracks 1 & 4 + Gate G-M3-FUTURE | **`UNAUTHORIZED`** ($0.00) |
| **Track 3: Scaling (20–40 Qubits)** | `MPS_STATEVECTOR` | High Performance Computing (HPC) nodes / GPU acceleration | Completion of Tracks 1 & 4 + Gate G-M3-FUTURE | **`UNAUTHORIZED`** ($0.00) |
| **Track 5: Real QPU Pilot** | `REAL_QPU` | IBM Quantum execution allocation + hardware credits | Successful Phase 1 & 2 + Gate G-M3-FUTURE | **`UNAUTHORIZED`** ($0.00) |
| **Track 6: Cross-Family Transfer** | `IDEAL_STATEVECTOR` | Standard classical simulation ($\sim 1\text{--}4\text{ GiB RAM}$) | Completion of Tracks 1 & 4 + Gate G-M3-FUTURE | **`UNAUTHORIZED`** ($0.00) |
