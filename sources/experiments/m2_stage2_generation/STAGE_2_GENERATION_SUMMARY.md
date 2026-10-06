# M2 Stage 2 — Deterministic Instance Generation Summary

Status: STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_COMPLETE
Date: 2026-10-06
Governing Protocol: `QIT_M2_BENCHMARK_PROTOCOL.md`
Configuration: `QIT_M2_BENCHMARK_CONFIG.json`

---

## 1. Execution Overview

- Total Matrix Slots Evaluated: 25 / 25
- Total Candidate Seed Attempts: 43
- Total Rejections Logged: 18
- Overall Success Rate: 100% of slots resolved deterministically through gates G1–G5.
- Zero manual seed substitution or human intervention.

### Rejection Breakdown by Gate:
- **G1 (Pressure Band)**: 0 (0 rejections; all combinatorial capacity configurations match target band)
- **G2 (Resource Asymmetry)**: 0 (0 rejections; random draws maintained strict pairwise cost divergence)
- **G3 (DROP Anti-Trivialization)**: 0 (0 rejections; cost penalty formula prevented all-DROP optimality)
- **G4 (Capacity Contention)**: 3 rejections (unconstrained optimum was capacity-feasible under HIGH/MEDIUM pressure)
- **G5 (Unique Optimum)**: 15 rejections (optimal solution degeneracy $g^* > 1$)

---

## 2. 25-Slot Resolution Matrix

| Slot ID | N | Band | Capacities | Initial Seed | Accepted Seed | Attempts | Exact Optimum $f^*$ | Optimum Degeneracy $g^*$ | Recomputed $\phi_F$ | Independent Validation |
|---|---|---|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | MEDIUM | (1, 1, 1) | 20261011 | 20271011 | 2 | 16 | 1 | 0.531250 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-DEV-N3-MED-02` | 3 | MEDIUM | (1, 1, 1) | 20261012 | 20261012 | 1 | 6 | 1 | 0.531250 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-DEV-N4-HIGH-01` | 4 | HIGH | (1, 1, 1) | 20261013 | 20261013 | 1 | 27 | 1 | 0.285156 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-DEV-N4-MED-01` | 4 | MEDIUM | (2, 1, 1) | 20261014 | 20281014 | 3 | 17 | 1 | 0.449219 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N3-MED-01` | 3 | MEDIUM | (1, 1, 1) | 20261021 | 20271021 | 2 | 5 | 1 | 0.531250 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N3-MED-02` | 3 | MEDIUM | (1, 1, 1) | 20261022 | 20261022 | 1 | 10 | 1 | 0.531250 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N3-LOW-01` | 3 | LOW | (2, 1, 1) | 20261021 | 20261021 | 1 | 17 | 1 | 0.671875 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N3-LOW-02` | 3 | LOW | (2, 1, 1) | 20261022 | 20261022 | 1 | 7 | 1 | 0.671875 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-HIGH-01` | 4 | HIGH | (1, 1, 1) | 20261021 | 20261021 | 1 | 24 | 1 | 0.285156 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-HIGH-02` | 4 | HIGH | (1, 1, 1) | 20261022 | 20261022 | 1 | 18 | 1 | 0.285156 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-MED-01` | 4 | MEDIUM | (2, 1, 1) | 20261021 | 20271021 | 2 | 11 | 1 | 0.449219 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-MED-02` | 4 | MEDIUM | (2, 1, 1) | 20261022 | 20261022 | 1 | 11 | 1 | 0.449219 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-LOW-01` | 4 | LOW | (2, 2, 2) | 20261021 | 20281021 | 3 | 6 | 1 | 0.847656 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N4-LOW-02` | 4 | LOW | (2, 2, 2) | 20261022 | 20261022 | 1 | 11 | 1 | 0.847656 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-HIGH-01` | 5 | HIGH | (1, 1, 1) | 20261021 | 20261021 | 1 | 32 | 1 | 0.132812 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-HIGH-02` | 5 | HIGH | (1, 1, 1) | 20261022 | 20261022 | 1 | 29 | 1 | 0.132812 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-MED-01` | 5 | MEDIUM | (2, 2, 1) | 20261021 | 20261021 | 1 | 20 | 1 | 0.445312 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-MED-02` | 5 | MEDIUM | (2, 2, 1) | 20261022 | 20261022 | 1 | 13 | 1 | 0.445312 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-LOW-01` | 5 | LOW | (3, 2, 2) | 20261021 | 20261021 | 1 | 19 | 1 | 0.777344 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N5-LOW-02` | 5 | LOW | (3, 2, 2) | 20261022 | 20321022 | 7 | 16 | 1 | 0.777344 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N6-HIGH-01` | 6 | HIGH | (2, 1, 1) | 20261021 | 20271021 | 2 | 36 | 1 | 0.132812 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N6-HIGH-02` | 6 | HIGH | (2, 1, 1) | 20261022 | 20271022 | 2 | 32 | 1 | 0.132812 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N6-MED-01` | 6 | MEDIUM | (2, 2, 2) | 20261021 | 20261021 | 1 | 22 | 1 | 0.506348 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N7-MED-01` | 7 | MEDIUM | (3, 2, 2) | 20261021 | 20281021 | 3 | 13 | 1 | 0.467896 | PASS (Exhaustive + HiGHS ILP) |
| `SLOT-EVAL-N8-MED-01` | 8 | MEDIUM | (3, 3, 2) | 20261021 | 20271021 | 2 | 26 | 1 | 0.472916 | PASS (Exhaustive + HiGHS ILP) |

---

## 3. Pre-Selected REAL_QPU Target Slots

Per the Stage 1 frozen protocol, the two physical execution target slots were pinned prior to generation strictly by metadata:
1. **`SLOT-EVAL-N3-MED-01`**:
   - $N=3$, MEDIUM pressure, capacities (1, 1, 1), replica 1.
   - Initial Seed: `20261021` -> Accepted Seed: `20271021` (resolved in 2 attempts; attempt 1 rejected by G4).
   - Exact optimum cost: $f^* = 5$, unique assignment: `['R1', 'R2', 'R3']`.
2. **`SLOT-EVAL-N4-MED-01`**:
   - $N=4$, MEDIUM pressure, capacities (2, 1, 1), replica 1.
   - Initial Seed: `20261021` -> Accepted Seed: `20271021` (resolved in 2 attempts; attempt 1 rejected by G4).
   - Exact optimum cost: $f^* = 11$, unique assignment: `['R1', 'R1', 'R3', 'R2']`.

No outcome-based substitution occurred.

---

## 4. Next Lifecycle Gate

`STAGE_3_INSTANCE_SET_FREEZE_PENDING`

- Stage 2 is COMPLETE.
- Cryptographic sealing of `QIT_M2_INSTANCES.json` belongs to Stage 3.
- DEV and EVAL remain LOCKED.
- REAL_QPU execution remains PROHIBITED.
