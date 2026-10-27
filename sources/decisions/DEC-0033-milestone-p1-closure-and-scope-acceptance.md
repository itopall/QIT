# DEC-0033 — Milestone P1 Formal Closure & Practical Scope Acceptance

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED`
- **Date:** 2026-10-27 (TASK_OPT_21D Milestone P1 Closure)
- **Scope:** Formal closure and scope acceptance of Milestone P1 (Practical Constraint & Business Rules Modeling: Multi-Attribute Worker Skills & Workload Bounds in CP-SAT); evaluation of synthetic pilot validation (TASK_OPT_21A), independent audit (TASK_OPT_21B), and evidence remediation (TASK_OPT_21C); definition of scope boundaries, residual risks, and handoff to Milestone P2.
- **Repository HEAD:** `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2` (matching `origin/main`)
- **Related Documents:**
  - Milestone P1 Closure Report: [`reports/milestone_p1_closure.md`](../../reports/milestone_p1_closure.md)
  - Preceding Decisions: [`DEC-0032-milestone-l4-closure-and-product-roadmap.md`](DEC-0032-milestone-l4-closure-and-product-roadmap.md), [`DEC-0031-cp-sat-default-solver-and-product-readiness.md`](DEC-0031-cp-sat-default-solver-and-product-readiness.md), [`DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md`](DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md)
  - Implementation & Pilot Reports: [`reports/task_opt_20a/implementation_report.md`](../../reports/task_opt_20a/implementation_report.md), [`reports/task_opt_21a/pilot_validation_report.md`](../../reports/task_opt_21a/pilot_validation_report.md), [`reports/task_opt_21c/evidence_remediation_report.md`](../../reports/task_opt_21c/evidence_remediation_report.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)

---

## 1. Context and Problem Statement

Following the completion of Milestone L4 (`DEC-0032`), which established Google OR-Tools CP-SAT as QIT's industrial classical optimization core, the roadmap prioritized practical constraint modeling over unneeded algorithmic exploration. Practical operational workforce and resource allocation requires modeling:
1. Multi-attribute skill compatibility (tasks requiring subsets of worker skill sets).
2. Workload balancing bounds ($W_r^{\min} \le \sum w_t x_{t,r} \le W_r^{\max}$), ensuring fairness and preventing worker overload/underload.
3. Linear DROP penalty trade-offs when resources or skills are insufficient.
4. Independent, mathematically rigorous verification of solutions and honest proof status reporting.

Milestone P1 executed across `TASK_OPT_20A` (model, solver adapter, validator, proof minting), `TASK_OPT_21A` (36-run synthetic pilot benchmark at 100, 250, and 500 tasks across 4 operational scenarios), `TASK_OPT_21B` (independent evidence audit), and `TASK_OPT_21C` (evidence remediation and automated integrity verification).

This decision records the formal evaluation of the evidence and the closure of Milestone P1.

---

## 2. Decision: Milestone P1 Formal Closure

Milestone P1 is formally declared **`CLOSED / ACCEPTED`**.

The implementation, validation, and audit evidence conclusively demonstrate that:
1. **Mathematical Correctness:** 36/36 pilot instances and 10/10 adversarial stress instances were solved without a single skill incompatibility, capacity violation, or workload range violation (0 violations across all runs).
2. **Proof Integrity:** 35/36 runs solved to certified global optimality (`OPTIMAL`, dual gap $\le 10^{-6}$) with valid cryptographic proofs. 1/36 run (`PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023`) reached the 10.0 s timeout with a valid feasible integer solution and was minted honestly with `proof_status: "NONE"`. Zero false optimality claims were made.
3. **Pigeonhole Proof on Timeout:** A formal combinatorial analysis proved that the S4 timeout instance mathematically mandates at least 5 dropped tasks due to rare skill scarcity (23 tasks requiring rare skills vs. total capacity 18), incurring an inescapable minimum penalty of $2,500.0$.
4. **Execution Scalability:** CP-SAT solved 500-task instances with a median runtime of 1,331.18 ms and a 95th percentile of 4,940.14 ms, well within interactive workstation thresholds.
5. **Cross-Surface Parity:** Native API, Service orchestration, CLI flags, REST API, and Web Decision Backend demonstrated 100% bit-for-bit identical objective values and assignment matrices.
6. **Reporting Remediation:** All discrepancies identified in the TASK_OPT_21B audit (memory metric high-water mark, evidence retention boundaries, timeout narrative) were remediated in TASK_OPT_21C and verified by automated regression tests (125/125 PASS).

---

## 3. Supporting Evidence

The acceptance is supported by immutable artifacts and verification suites:
- **Pilot Results Matrix:** `reports/task_opt_21a/pilot_results.json` (SHA-256: `60b086a33c5444b8a252b74400455f81fb85f676785d988d448b6528c004e1e4`).
- **Remediation & Integrity Report:** `reports/task_opt_21c/evidence_remediation_report.md` (SHA-256: `1776139b9f1b42a7bc1730c464a177a639c520893f40d1c2a4dc6efab044c224`).
- **Test Regression:** 125/125 passing tests, including 6 automated evidence integrity checks in `tests/test_opt21c_evidence_integrity.py`.
- **M3 Preservation:** Byte-for-byte SHA-256 preservation of all 1,491 frozen M3 research files verified against `baseline_m3_hashes.json`.

---

## 4. Alternatives Considered and Rejected

1. **Alternative 1: Keep Milestone P1 Open Until All Instances Solve to Certified Optimality Within 10 Seconds**
   - *Reason for Rejection:* In NP-hard combinatorial optimization, rare instances under adversarial constraint coupling will inevitably stress branch-and-cut linear relaxation bounds. The system behaved correctly and honestly by returning a valid feasible integer solution, reporting the exact dual gap, and setting `proof_status: "NONE"`. Withholding milestone closure for a heuristic timeout tuning is counter to honest scientific reporting.
2. **Alternative 2: Expand Scope to Include Real Customer Data Ingestion in P1**
   - *Reason for Rejection:* Violates staged milestone boundaries established in DEC-0032. Tabular parsing, dirty input sanitization, and enterprise data schemas belong strictly to Milestone P2-A.
3. **Alternative 3: Re-execute Full 36-Run Pilot Suite During Remediation**
   - *Reason for Rejection:* Rejected by TASK_OPT_21C mandate. The raw execution logs and instance files were verified intact via SHA-256 digests. Rerunning would expend unnecessary compute and risk nondeterministic timing jitter without providing new scientific information.

---

## 5. Scope Boundaries: Accepted vs. Deferred

### Accepted in Milestone P1:
- Multi-attribute skill compatibility (subset matching semantics) in CP-SAT and validator.
- Task-count capacity limits and min/max weighted workload balancing bounds in CP-SAT and validator.
- Linear DROP penalty formulation and dropped-task exemption logic.
- Independent mathematical validation engine (`validate_resource_allocation`).
- Honest proof status classification (`VALIDATED_PROVEN_OPTIMAL` vs. `NONE`).
- Verified 5-surface invocation parity (Direct, Service, CLI, REST API, Web Backend).
- Deterministic synthetic pilot harness at 100, 250, and 500 tasks.

### Explicitly Deferred to Future Milestones:
- **Milestone P2-A:** Tabular business data import (CSV/XLSX), fuzzy header mapping, dirty input validation.
- **Milestone P2-B:** Interactive web UI, visual assignment matrix, capacity heatmaps, drop explanation diagnostics, and browser-based smoke tests.
- **Milestone P2-C:** Presolve heuristics and conflict graphs to tighten dual bounds on combinatorial stress instances.
- **Milestones P4–P5:** Complex temporal scheduling (precedence, setup times), multi-worker production concurrency, cgroup v2 resource containment, and Docker packaging.

---

## 6. Consequences

- **Positive:** QIT now possesses a mathematically certified, practical resource allocation engine capable of modeling realistic workforce skills and workload balancing constraints at scales up to 500 tasks in seconds.
- **Positive:** Proof integrity is rigorously established: feasible solutions without optimality proofs are never misrepresented as optimal.
- **Neutral:** Linux process memory tracking is established as `ru_maxrss` cumulative high-water mark; per-solve transient allocations remain uninstrumented until cgroup containerization.
- **Operational:** Development can proceed immediately to user-facing workflows and data ingestion (Milestone P2) without unresolved solver defects.

---

## 7. Residual Risks & Mitigation Plan

| Risk ID | Description | Impact | Mitigation Plan |
|---|---|---|---|
| **P1-R1** | Combinatorial skill scarcity causing loose LP dual bounds and timeouts | Medium | Implement pre-solve conflict clique cuts in P2-C; expose configurable timeouts in UI |
| **P1-R2** | User input errors (invalid skill names, impossible workload ranges) | High | Implement comprehensive schema validation and row-level diagnostics in P2-A |
| **P1-R3** | Lack of browser UI validation for new constraint visualizers | Medium | Implement dedicated Playwright/Selenium browser test suite in P2-B |

---

## 8. Relationship to DEC-0031 and DEC-0032

- **DEC-0031:** Established Google OR-Tools CP-SAT as the recommended default classical optimization candidate for bipartite resource allocation. DEC-0033 validates that CP-SAT successfully scales to multi-attribute skills and workload balancing constraints.
- **DEC-0032:** Formally closed Milestone L4 and chartered Milestone P1 as the highest-priority practical roadmap milestone. DEC-0033 formally closes Milestone P1 and confirms the activation of Milestone P2.

---

## 9. Immediate Next Milestone & Gate

- **Next Milestone:** `Milestone P2 — Operative Usability & Interactive Schedule Management`
- **Next Formal Gate:** `MILESTONE_P2_PLANNING_GATE`
- **First Planned Task in P2:** `TASK_OPT_22A: BUSINESS DATA INGESTION & ROBUST TABULAR VALIDATION (CSV/XLSX)`
