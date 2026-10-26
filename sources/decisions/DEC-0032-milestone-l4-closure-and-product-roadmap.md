# DEC-0032 — Milestone L4 Formal Closure & Practical Product Roadmap

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED`
- **Date:** 2026-10-27 (TASK_OPT_19A Milestone L4 Closure & Product Roadmap)
- **Scope:** Formal closure of Milestone L4 (Classical Industrial Optimization & Exact-Heuristic Synergy); evaluation of verified operational acceptance; ranking and definition of future practical product milestones; and specification of the next bounded implementation task.
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted modifications preserved)
- **Related Documents:**
  - Governing Decisions: [`DEC-0031-cp-sat-default-solver-and-product-readiness.md`](DEC-0031-cp-sat-default-solver-and-product-readiness.md), [`DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md`](DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md), [`DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md`](DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md)
  - Milestone L4 Closure Report: [`reports/milestone_l4_closure.md`](../../reports/milestone_l4_closure.md)
  - Operational Acceptance Reports: [`reports/task_opt_18a/implementation_report.md`](../../reports/task_opt_18a/implementation_report.md), [`reports/task_opt_18b/operational_acceptance.md`](../../reports/task_opt_18b/operational_acceptance.md)
  - Preceding Handoff: [`sources/handoffs/2026-10-27-task-opt-18c-acceptance-rework-and-closure.md`](../handoffs/2026-10-27-task-opt-18c-acceptance-rework-and-closure.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)

---

## 1. Context and Audit of Milestone L4

Milestone L4 was initiated to establish a rigorous, scalable classical optimization capability following the formal closure of the DEC-0029 quantum subproblem research branch (`DEC-0030`).

Through TASK_OPT_17A–17C and TASK_OPT_18A–18C, the following verified milestones were achieved:
1. **Solver Scalability Verification (TASK_OPT_17B):** 16/16 scaling instances ($N \in \{100, 200, 500, 1000\}$ across 4 adversarial families) solved to certified global optimality (`OPTIMAL`, 0.00% gap) with mean solver runtime of 204.55 ms at $N=1000$.
2. **Default Architecture Selection (DEC-0031):** Google OR-Tools CP-SAT established as recommended default solver candidate for bipartite constrained resource allocation.
3. **Operational Pipeline Integration (TASK_OPT_18A):** CP-SAT integrated into solver registry, auto-selector, CLI (`--cp-sat-*` flags), REST API (`cp_sat` envelope), subprocess worker, and Web UI.
4. **End-to-End Operational Acceptance (TASK_OPT_18B/18C):** Rework addressed all UI and test synchronization defects. Full regression suite verified at **94/94 PASS** (45.58 s). Real headless browser automation, CLI, and HTTP API smoke tests confirmed operational validity.
5. **Independent Mathematical Verification:** Cryptographic proof minting (`VALIDATED_PROVEN_OPTIMAL`) and independent constraint validation (`validate_resource_allocation`) verified live.
6. **Disclaimers:** Strictly `NO_DEMONSTRATED_QUANTUM_ADVANTAGE` and `NO_PRODUCTION_READINESS_CLAIM`. Execution is verified on local Linux single-worker environment.

**Verdict:** Milestone L4 is formally **CLOSED AND ACCEPTED**.

---

## 2. Product Architecture Evaluation & Roadmap Ranking

An architectural evaluation of the current QIT repository was performed against five practical product development domains. Rankings are established based on actual repository gaps and practical end-user utility, adhering to the principle of prioritizing user value over unneeded algorithmic exploration.

### Evaluation Criteria & Findings:

1. **Real-World Input & Constraint Modeling (RANK 1 — HIGHEST VALUE):**
   - *Current State:* CP-SAT adapter supports only flat bipartite task-resource matching with scalar capacities, task eligibility lists, uniform/custom costs, and scalar DROP penalties.
   - *Gaps:* In practical business operations, tasks require multiple employee skills/certifications, minimum worker workload bounds (fairness/balancing), and time/shift availability.
   - *Value:* Extremely high. CP-SAT solves these constraints natively with negligible overhead. Unlocking rich constraint modeling transforms QIT from a toy benchmark harness into a practical workforce and resource allocation tool.

2. **User-Facing Workflow and Result Usability (RANK 2):**
   - *Current State:* Web interface provides basic HTML table outputs and JSON viewer.
   - *Gaps:* No visual capacity utilization bars, no assignment matrix view, no explanation of why dropped tasks could not be assigned, and no interactive override capability.
   - *Value:* High. Solves adoption barriers for operational planners who cannot interpret raw JSON payloads.

3. **Import/Export and External Integration (RANK 3):**
   - *Current State:* Web interface accepts rudimentary CSV/XLSX uploads; backend has minimal parsing validation.
   - *Gaps:* Lacks robust tabular schema validation, row-level error reporting for dirty inputs, customizable column mapping, and bulk export of certified schedules to Excel/CSV.
   - *Value:* Medium-High. Essential for integrating with existing business workflows and spreadsheets.

4. **Complex Scheduling Support (RANK 4):**
   - *Current State:* Scheduling is limited to parallel machine makespan minimization without precedence graphs or setup times.
   - *Gaps:* No support for task dependencies, precedence graphs, machine calendars, or sequence-dependent setup times.
   - *Value:* Medium. Valuable for manufacturing operations, but secondary to solidifying workforce and resource allocation constraints.

5. **Operational Reliability and Deployment Readiness (RANK 5):**
   - *Current State:* Single-process local execution, basic systemd/nginx setup on loopback (Pilot-11B).
   - *Gaps:* No multi-worker concurrency, no cgroup v2 process tree memory enforcement, no container packaging (Docker/Helm), and no telemetry exporters (Prometheus/OTel).
   - *Value:* Medium-Low at this stage. Operational deployment hardening is necessary for IT release, but premature before core business modeling and data ingestion are mature.

---

## 3. Product Roadmap Definition

Based on the evaluation, the practical product roadmap is established:

```
[Milestone L4: Industrial CP-SAT Core] (CLOSED)
                │
                ▼
[Milestone P1: Practical Constraint & Business Rules Modeling] (CURRENT TARGET)
                │
                ▼
[Milestone P2: Operative Usability & Interactive Schedule Management]
                │
                ▼
[Milestone P3: Enterprise Data Ingestion & Tabular Integration]
                │
                ▼
[Milestone P4: Temporal & Precedence Scheduling Engine]
                │
                ▼
[Milestone P5: Production Hardening & Scaled Deployment]
```

---

## 4. Next Milestone: Milestone P1

- **Title:** `Milestone P1: Practical Constraint & Business Rules Modeling`
- **Objective:** Extend the canonical resource allocation schema, CP-SAT solver formulation, and independent validator to support multi-attribute worker skills and workload balancing constraints without sacrificing certified optimality or performance.
- **Scientific Boundary:** Purely classical modeling. No quantum methods authorized.

---

## 5. Next Implementation Task: TASK_OPT_20A

- **Task Identifier:** `TASK_OPT_20A: REAL-WORLD CONSTRAINT MODELING — MULTI-ATTRIBUTE WORKER SKILLS & WORKLOAD BALANCING IN CP-SAT`
- **Scope:**
  1. Extend `ResourceAllocationProblem` to support task skill requirements (`required_skills`), resource skill capabilities (`skills`), and per-resource min/max capacity ranges ($[C_r^{\min}, C_r^{\max}]$).
  2. Implement skill eligibility filtering and min/max capacity constraints in `CPSATSolverAdapter`.
  3. Extend `validate_resource_allocation` to independently verify skill compatibility and workload bounds.
  4. Ensure certified proof minting (`VALIDATED_PROVEN_OPTIMAL`) reflects the updated mathematical model.
  5. Provide detailed error reporting for skill-based infeasibilities (422 `NO_FEASIBLE_ALLOCATION`).
  6. Deliver full automated test suite with 100% regression pass.
