# DEC-0015 — Formal Opening of Milestone 2 (M2)

Status: ACCEPTED
Decision date: 2026-10-06
Authority: Main Orchestration Milestone Opening Review
Scope: Milestone 2 Lifecycle Transition and Scope Authorization

---

## 1. Decision Summary

Formally open **Milestone 2 (M2)**: `M2 — Multi-Instance Generalization and Scaling Characterization`.

Milestone 1 (M1) remains **COMPLETE / CLOSED** under DEC-0012 and DEC-0013 and is not reopened.

This decision activates workstream `benchmark` for M2 execution under the frozen Stage 1 architecture (DEC-0014) and transitions the project-wide gate from `NEXT_MILESTONE_REQUIRES_SCOPING` to `STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_PENDING`.

---

## 2. Milestone Baseline & Boundaries

- **M1 Closure Continuity**: M1 established a single-instance end-to-end pipeline through real hardware on `ibm_fez` with zero quantum advantage claimed and documented auditability exceptions. M1 is closed.
- **M2 Scope Boundary**: M2 evaluates multi-instance generalization across 25 matrix slots, constraint pressure regimes (HIGH, MEDIUM, LOW), and scaling up to $N=8$.
- **Quantum Advantage Claim**: **NONE**. Quantum advantage is neither assumed nor an M2 success criterion.
- **Decomposition Workstream**: Remains **PARKED** for Milestone 3 (M3).
- **Execution Guardrails**: Stage 1 freezes the architecture only. Deterministic instance generation (Stage 2) is pending and has not executed. No accepted seeds, instance IDs, or instance digests are asserted prior to execution through acceptance gates G1–G5.

---

## 3. Workstream Status Transitions

- `architecture`: M1 COMPLETE; M2 Stage 1 Protocol Architecture ACCEPTED / FROZEN.
- `benchmark`: **ACTIVE** (M2 Stage 1 complete; current gate: `STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_PENDING`).
- `quantum-core`: M1 COMPLETE; baseline encoding (`ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`) accepted for M2.
- `ibm-qpu`: PRIMARY_CAMPAIGN_CLOSED for M1; physical slots `SLOT-EVAL-N3-MED-01` and `SLOT-EVAL-N4-MED-01` pre-pinned by metadata for M2, hardware execution strictly blocked until Stage 8 explicit human approval.
- `decomposition`: PARKED pending M3 scoping.
- `problem-library`: PARKED pending next-milestone scoping.
- `research-lab`: PARKED pending next-milestone scoping.

---

## 4. Current Gate

`STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_PENDING`
