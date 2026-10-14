# Task 31B — Blind Fixture Generation, Oracle Verification and Freeze

**Evidence Class:** `CLASSICAL_EXACT`  
**Governing Protocol:** `experiments/task31a/preregistration.md` (Version `v1.0.0-task31a-canonical`)  
**Protocol Manifest:** `experiments/task31a/freeze_manifest.md`  
**Date:** 2026-10-15  
**Final Status:** `FROZEN_AND_VALIDATED`  
**Shortfalls:** **0**

---

## Overview

Task 31B implements the deterministic fixture generation, classical screening, independent oracle validation, and blind freeze defined in `experiments/task31a/` ([`experiments/task31a/preregistration.md`](../task31a/preregistration.md), [`experiments/task31a/fixture_design.md`](../task31a/fixture_design.md)).

All 32 fixtures were generated using the standard library `random.Random` with the frozen deterministic seed formula:
$$\text{Seed}(s, a) = (20271101 + 20000 \times (s - 1) + 7919 \times a) \pmod{2^{31} - 1}$$
tested against hard constraint screening gates ($n \le 18$, $|\text{candidates}(j)| \ge 2$, oracle combinations $\le 200,000$, duplicate instance exclusions), validated via exhaustive independent oracle verification ([`scripts/task28a_pilot_oracle.py`](../../scripts/task28a_pilot_oracle.py)), and confirmed against full QUBO zero-energy state set equality.

**Strict Blind Freeze:** Zero QAOA circuit generation, statevector simulation, shot sampling, or angle tuning was performed during this task.

---

## Generation & Target Summary

- **Total Target Slots:** 32
- **Accepted Fixtures:** **32 / 32** (100% completion)
  - **Group A (Ultra-Sparse, $N_{\text{feas}} = 1$):** **16 / 16** accepted (`fixture_01` to `fixture_16`).
  - **Group B (Moderate, $6 \le N_{\text{feas}} \le 20$):** **16 / 16** accepted (`fixture_17` to `fixture_32`).
- **Shortfall Slots:** **0** (No shortfall).
- **Total Attempts Evaluated:** 464 attempts (32 accepted, 432 rejected).
- **Rejection Breakdown:**
  - `REJECT_FEASIBILITY_COUNT_OUT_OF_BAND`: 223
  - `REJECT_TRIVIAL_CANDIDATE`: 118
  - `REJECT_QUBIT_BOUND_EXCEEDED`: 91
  - `REJECT_DUPLICATE_INSTANCE`: 0
  - `REJECT_COMBINATION_CEILING_EXCEEDED`: 0
  - `REJECT_QUBO_ORACLE_MISMATCH`: 0

---

## Artifacts

1. [`experiments/task31b/generator.py`](generator.py): Deterministic fixture generator, screening filter, and oracle validator.
2. [`experiments/task31b/generator_audit.json`](generator_audit.json): Complete attempt-by-attempt audit log for all 32 slots (464 total sequential attempt records).
3. [`experiments/task31b/fixture_manifest.json`](fixture_manifest.json): Full metadata, problem parameters, qubit counts, and cryptographic digests for all 32 fixtures.
4. [`experiments/task31b/test_generator.py`](test_generator.py): Classical unit tests verifying Task 31A protocol integrity, seed vectors, reproducibility, oracle validity, and audit completeness (6/6 PASS).
5. [`fixtures/task31b/`](../../fixtures/task31b/): Directory containing canonical JSON definitions for all 32 accepted fixtures (`fixture_01`–`fixture_32`) and [`sha256.json`](../../fixtures/task31b/sha256.json) manifest.
6. [`experiments/task31b/closure.md`](closure.md): Canonical closure report and evidence inventory.
