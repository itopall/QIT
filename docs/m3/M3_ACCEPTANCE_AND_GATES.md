# Milestone M3 — Acceptance Criteria, Governance & Gate Definitions

**Document Type:** Formal Acceptance Specification & Gate Architecture  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Status:** `DRAFT_READY_FOR_REVIEW`  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md)  
**Starting Gate:** `M3_CHARTER_APPROVAL_PENDING`  
**Target Gate:** `G-M3-0 / M3_CHARTER_DRAFT_READY_FOR_REVIEW`  
**Decision Authority:** Human Operator & ChatGPT Research Auditor

---

## 1. Task 0 Acceptance Checklist (PASS Criteria Verification)

The purpose of Task 0 is strictly research planning, governance formulation, and protocol drafting. The deliverables must satisfy all ten verification criteria to achieve `PASS`:

| # | Criterion | Verification Status in Task 0 Draft | Location Reference |
| :-: | :--- | :---: | :--- |
| **C1** | **Research Questions & Hypotheses are Measurable:** Formulated with explicit estimands, comparisons, and rejection criteria. | **PASS** | [`M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md) §3 |
| **C2** | **Strict Scope Boundary Enforced:** Only Track 1 and Track 4 are in active scope; Tracks 2, 3, 5, and 6 are deferred to proposed status. | **PASS** | [`M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md) §2 |
| **C3** | **Primary & Secondary Metrics Defined:** Exact formulas and definitions provided for finite sampling ($K \in \{256, 1024, 4096\}$) and classical cost accounting. | **PASS** | [`TRACK1_ANALYTIC_PROTOCOL.md`](TRACK1_ANALYTIC_PROTOCOL.md) §2<br>[`TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md) §5 |
| **C4** | **Uncertainty & Negative Result Reporting:** Rules mandate uncensored preservation of individual fixture failures and separate analytic certainty from empirical sampling. | **PASS** | [`M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md) §4, §6<br>[`TRACK1_ANALYTIC_PROTOCOL.md`](TRACK1_ANALYTIC_PROTOCOL.md) §3 |
| **C5** | **Hypothesis Testing & Multiplicity Policies:** Formal criteria established; H1.1 and H1.3 classified as mathematical identities (not empirical discoveries); H1.2 explicitly classified as `EXPLORATORY / POST_HOC` due to post-inspection threshold selection; multiplicity approach defined. | **PASS** | [`TRACK1_ANALYTIC_PROTOCOL.md`](TRACK1_ANALYTIC_PROTOCOL.md) §6 |
| **C6** | **Resource Ceilings & Proposed Envelopes:** Execution budgets for future phases bounded and explicitly marked `PROPOSED / APPROVAL_REQUIRED`. | **PASS** | [`M3_BUDGET_PROPOSAL.md`](M3_BUDGET_PROPOSAL.md) §2 |
| **C7** | **Evidence Classes Strictly Separated:** `IDEAL_STATEVECTOR_DERIVED_ANALYTIC`, `IDEAL_SHOTS`, and classical evidence classes explicitly partitioned. | **PASS** | [`M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md) §4 |
| **C8** | **Historical Baseline Invariance:** Past task evidence (Task 29, Task 30, Task 31A–31D) preserved byte-for-byte; zero modification of frozen manifests. | **PASS** | Worktree verified against HEAD `246516eb2fea76327399704777464ff56c148c11` |
| **C9** | **Execution Prohibition Compliance:** Exactly 0 real QAOA evaluations, 0 shot samples, 0 classical benchmark runs, 0 QPU calls, 0 remote pushes. | **PASS** | Strictly enforced |
| **C10** | **Decision Gate Governance Clear:** Explicit human decision gates specified; Task 0 cannot open any gate unilaterally. | **PASS** | [`M3_ACCEPTANCE_AND_GATES.md`](M3_ACCEPTANCE_AND_GATES.md) §3 |

---

## 2. Research Evaluation Outcome Classifications

For all future experimental phases under Milestone M3, experimental outcomes must be categorized into one of four immutable verdicts:

```mermaid
graph TD
    Data[Experimental / Analytic Execution] --> Integrity{Protocol & Integrity Intact?}
    Integrity -- No --> INVALID[INVALID: Execution or Data Integrity Failure]
    Integrity -- Yes --> Power{Power / Preconditions Met?}
    Power -- No --> INCONCLUSIVE[INCONCLUSIVE: Underpowered / Data Shortfall]
    Power -- Yes --> Result{Pre-Registered Thresholds Achieved?}
    Result -- Yes --> SUPPORTED[SUPPORTED: Confirmatory Finding]
    Result -- No --> NOT_SUPPORTED[NOT_SUPPORTED: Null Retained / First-Class Finding]
```

### 2.1 `SUPPORTED`
- The pre-registered statistical test rejects the null hypothesis at the specified significance level ($\alpha = 0.05$).
- The pre-registered effect size threshold is met or exceeded.
- Protocol compliance is complete with zero unapproved deviations.

### 2.2 `NOT_SUPPORTED`
- The pre-registered test fails to reject the null hypothesis, or the observed direction is contrary to prediction.
- This outcome is treated as a **first-class scientific result**, preserved in project records without censorship, downplaying, or selective reporting.

### 2.3 `INCONCLUSIVE`
- Sample size, execution shortfall, or numerical variance violates pre-registered statistical power assumptions.
- Technical execution completed, but scientific inference cannot be drawn rigorously under the pre-registered decision rules.
- **Missing Telemetry Rule:** If critical quantum cost telemetry (such as physical QPU execution $C_4$, decoding $C_5$, or queue overhead $C_7$) is `NOT_MEASURED`, no empirical superiority or inferiority claim can be declared. Comparative hypotheses evaluated under missing hardware telemetry must evaluate strictly to `INCONCLUSIVE`.

### 2.4 `INVALID`
- A protocol violation, data corruption, unauthorized seed selection, unmitigated hardware crash, or ledger anomaly occurred.
- Any resulting data is disqualified from confirmatory scientific claims.

---

## 3. Human Decision Gate Architecture

To ensure total human oversight and prevent autonomous agent drift, all progression across Milestone M3 is controlled by six explicit decision gates:

```text
G-M3-0 ──────> G-M3-1A ──────> G-M3-1B ──────> G-M3-FUTURE
  │
  └──────────> G-M3-4A ──────> G-M3-4B
```

### Gate G-M3-0 — Research Charter & Governance Review
- **Authority:** Human Operator & ChatGPT Research Auditor.
- **Prerequisite:** Task 0 deliverables complete and validated against PASS criteria.
- **Scope of Decision:** Formal scientific acceptance of [`M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md), [`TRACK1_ANALYTIC_PROTOCOL.md`](TRACK1_ANALYTIC_PROTOCOL.md), [`TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md), [`M3_ACCEPTANCE_AND_GATES.md`](M3_ACCEPTANCE_AND_GATES.md), and [`M3_BUDGET_PROPOSAL.md`](M3_BUDGET_PROPOSAL.md).
- **Outcome:** Milestone M3 moves from `PROPOSED` to `AUTHORIZED_FOR_IMPLEMENTATION`.

### Gate G-M3-1A — Track 1 Analytic Authorization
- **Authority:** Human Operator.
- **Prerequisite:** Gate G-M3-0 approved.
- **Scope of Decision:** Authorization to run the purely analytical calculation script on the frozen Task 31D results (`experiments/task31d/transfer_results.json`) to compute finite-shot probabilities for $K \in \{256, 1024, 4096\}$.
- **Constraints:** Pure CPU linear algebra / algebraic formulas; zero Qiskit execution; proposed runtime ceiling Monotonic $\le 30.0$ seconds wall-clock (expected $< 5.0$ seconds); RAM ceiling $512\text{ MiB}$ physical RSS. (Status: `PROPOSED / APPROVAL_REQUIRED` — Gate G-M3-1A is not unlocked; zero execution authorization exists in Task 0).

### Gate G-M3-1B — Track 1 Shot Simulation Authorization
- **Authority:** Human Operator & ChatGPT Research Auditor.
- **Prerequisite:** Gate G-M3-1A completed, results reviewed, and formal justification established for physical Aer shot simulation.
- **Scope of Decision:** Authorization to execute Qiskit Aer shot sampling across 32 fixtures, locking PRNG seeds, replication counts ($R=10$), and CPU shot budgets.
- **Evidence Class:** `IDEAL_SHOTS`.

### Gate G-M3-4A — Track 4 Benchmark Design Freeze
- **Authority:** Human Operator & ChatGPT Research Auditor.
- **Prerequisite:** Gate G-M3-0 approved.
- **Scope of Decision:** Review and cryptographic freeze of the unified classical comparison harness (`benchmark_harness.py`), ensuring fair cost accounting, identical independent validator calls, and memory tracking.

### Gate G-M3-4B — Track 4 Benchmark Execution Authorization
- **Authority:** Human Operator.
- **Prerequisite:** Gate G-M3-4A approved.
- **Scope of Decision:** Authorization to execute the standardized classical solver suite (CP-SAT, DFS, Greedy, Randomized Search) and extract transpiled quantum circuit costs across the 32 fixtures.

### Gate G-M3-FUTURE — Phase 2/3 Extension Gate
- **Authority:** Human Operator & ChatGPT Research Auditor.
- **Prerequisite:** Phase 1 (Tracks 1 and 4) completed and closed with formal closure reports.
- **Scope of Decision:** Formal review of whether to open Track 2 (Noise Sensitivity), Track 3 (Scaling to 20–40 Qubits), Track 5 (Real QPU Pilot), or Track 6 (Cross-Family Transfer). Requires separate charters, protocols, and budget allocations.

---

## 4. Pre-Registration & Data Integrity Standards

1. **Independent Pre-Registration:**  
   Milestone M3 must not conflate its hypotheses with Task 31A. An independent pre-registration manifest must be frozen prior to any computational execution.
2. **Prior Knowledge Disclosure:**  
   Because Task 31D data has already been inspected, all Track 1 analytical hypotheses must explicitly disclose their status as **Prospective Hypotheses on Existing Statevector Data**.
3. **Immutability of Historical Evidence:**  
   The frozen manifests of Task 31A ([`experiments/task31a/freeze_manifest.md`](../../experiments/task31a/freeze_manifest.md)), Task 31B fixtures ([`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)), and Task 31D results ([`experiments/task31d/transfer_results.json`](../../experiments/task31d/transfer_results.json)) must remain unmodified.
4. **Transparent Labeling of Exploratory Post-Hoc Adjustments:**  
   Any threshold, metric, or subgroup split decided after observing data must be permanently labeled as `POST_HOC` or `EXPLORATORY` (specifically H1.2, whose 1% zero-risk and 25% fixture thresholds were formulated after inspecting Task 31D empirical results). Confirmatory status can only be granted to hypotheses frozen before execution.
5. **Effect Size & Confidence Interval Requirement:**  
   Statistical significance ($p$-value) alone is never sufficient. Every finding must report an appropriate effect size (e.g., Hodges–Lehmann pseudomedian, risk difference, rank-biserial correlation) and a 95% confidence interval.
