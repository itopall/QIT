# Handoff: TASK_OPT_15C — Scientific Synthesis and Milestone Decision

- **Date:** 2026-10-26
- **Source Task:** `TASK_OPT_15C: SCIENTIFIC SYNTHESIS AND MILESTONE DECISION`
- **Preceding Tasks:** `TASK_OPT_14A` (Adversarial Benchmark Discovery), `TASK_OPT_14B` (Adversarial Validation), `TASK_OPT_15A` (Hybrid Decomposition Pilot), `TASK_OPT_15B` (Quantum Subproblem Adapter & Comparison)
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree preserved)
- **Status:** `REVIEW_ACCEPTED / MILESTONE_DECIDED (DEC-0029)`

---

## 1. Summary of Evidence Verification

The evidence across TASK_OPT_14A through TASK_OPT_15B was independently audited and programmatically verified:
- **48 Adversarial Candidates:** 100% verified across manifest digests, in-file `sha256`, and canonical JSON serialization hashes ([`reports/task_opt_14a/adversarial_manifest.json`](../../reports/task_opt_14a/adversarial_manifest.json); status: `CANDIDATE_UNSEALED`).
- **480 Classical Benchmark Trials:** 240/240 CP-SAT trials certified `PROVEN_OPTIMAL` with zero dual gap; 240/240 heuristic trials feasible; 39/48 instances (81.25%) exposed certified heuristic gaps of up to 93.15% that persisted deterministically across repeats ([`reports/task_opt_14b/adversarial_validation.json`](../../reports/task_opt_14b/adversarial_validation.json)).
- **600 Classical Decomposition Evaluations:** 12 candidate instances ($N=25$) evaluated over 50 neighborhoods each; 100.0% agreement between combinatorial enumeration and CP-SAT; 9/12 instances improved, closing an average of 13.05% of the initial gap ([`reports/task_opt_15a/pilot_decomposition_report.json`](../../reports/task_opt_15a/pilot_decomposition_report.json)).
- **99 Quantum Subproblem Evaluations:** 99 neighborhoods evaluated with QAOA ($p=1$, 1024 shots each = 101,376 total shots). Exactly 194 feasible shots observed (0.1914% feasibility rate; 20 neighborhoods yielded 0 feasible shots). QAOA raw achieved 0/99 accepted moves. Classical enumeration and CP-SAT found improving moves in 31/99 neighborhoods with 100% solver agreement ([`reports/task_opt_15b/quantum_subproblem_report.json`](../../reports/task_opt_15b/quantum_subproblem_report.json)).
- **Classical Speedup:** Classical enumeration solved subproblems in **0.65 ms** (**566x faster** than QAOA total runtime of 366.5 ms); CP-SAT solved them in **2.81 ms** (**131x faster**).
- **Repair Control Attribution:** QAOA Repaired and Random Repaired reached identical certified optimums ($N_{\text{repair}} = 3$), confirming that solution recovery is driven by the classical repair heuristic rather than quantum state preparation.
- **Audit Findings Disclosed:** Corrected discovery report text discrepancies (39 positive vs 36 in draft text) and qualified speedup claims (verified 566x mean vs ~1700x tail figure).

---

## 2. Key Scientific Findings

1. **Combating Local Search Traps:** Classical 4-task decomposition successfully resolves cyclic traps and displacement chains because evaluating all 256 states at once executes multi-task coordinated exchanges without traversing intermediate infeasible or high-cost states.
2. **Subspace Leakage and Encoding Penalty:** One-hot encoding maps 256 logical assignments into a 65,536-dimensional Hilbert space (99.61% invalid). Standard transverse X-mixers and soft penalty Hamiltonians cannot contain the wavepacket in the valid subspace, leading to a catastrophic feasibility deficit (0.191%).
3. **Absence of Quantum Advantage:** Gate-level simulated QAOA at depth $p=1$ achieves **zero accepted improvements** and is over 500x slower than classical exhaustive search. There is **zero demonstrated quantum advantage**.
4. **Classical Repair Masks Quantum Inefficacy:** Solution quality from repaired quantum sampling is completely reproducible by repairing uniform random bitstrings, proving that classical repair masks the lack of quantum optimization signal.

---

## 3. Architecture Decision & Recommended Next Task

**DEC-0029 Verdict:** Adopt **Option C: Measurable-Evidence Hybrid Architecture** with classical large-neighborhood search (Option B) as the operational solver engine.
- Quantum subproblem solving is parked as an optional research module.
- Strict stopping rule: Expensive quantum experiments and physical QPU executions are strictly prohibited until constraint-preserving formulations (e.g. XY mixers) demonstrate $\ge 50\%$ feasible sampling and statistically significant enrichment over classical random controls in simulation.

**Recommended Next Implementation Task (TASK_OPT_16A):**
1. Implement adaptive multi-neighborhood classical search ($k \in \{4, 6\}$ tasks) with CP-SAT subproblem solving to maximize classical benchmark performance on adversarial instances.
2. Formulate an analytical/simulation-only comparison of constraint-preserving XY mixers versus unconstrained X mixers on 4-task subproblems to evaluate whether subspace leakage can be mitigated before any quantum execution is considered.

---

## 4. Governing Documents

- Decision Record: [`sources/decisions/DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md`](../decisions/DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md)
- Canonical Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
- Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
