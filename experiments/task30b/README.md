# Task 30B — Fixture Generation, Oracle Verification and Blind Freeze

**Evidence Class:** `CLASSICAL_EXACT`
**Governing Protocol:** `experiments/task30a/protocol.md` (Version `v1.0.0-canonical`)
**Protocol SHA-256:** `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4`
**Date:** 2026-10-14

---

## Overview

Task 30B implements the deterministic fixture generation and verification pipeline defined in `experiments/task30a/protocol.md`.

All candidate fixtures were generated using Python standard library `random.Random` with pre-registered deterministic seeds, tested against hard constraint bounds ($n \le 18$, $|\text{candidates}(j)| \ge 2$, oracle combinations $\le 200,000$), validated via exhaustive independent oracle check (`scripts/task28a_pilot_oracle.py`), and confirmed against full QUBO zero-energy state set equality.

Zero QAOA simulation, statevector calculation, or shot sampling was performed during this task (Strict Blind Freeze).

---

## Generation & Shortfall Summary

Per protocol rules, each slot was allocated a maximum of 100 attempts ($a \in [0, 99]$). If a tier quota could not be fulfilled within 100 attempts, protocol rules strictly prohibited relaxing parameters or cherry-picking seeds; instead, `SHORTFALL_REPORTED` was recorded.

- **Total Slots:** 12
- **Accepted Fixtures:** 10
  - Katman 1 (Ultra-Sparse, $N_{\text{feas}} = 1$): 2 / 4 accepted (`fixture_01`, `fixture_04`).
    - Slot 2: `SHORTFALL_REPORTED` (100 attempts exhausted; 77 qubit bound, 14 underconstrained, 16 out of tier).
    - Slot 3: `SHORTFALL_REPORTED` (100 attempts exhausted; 62 qubit bound, 14 underconstrained, 24 out of tier).
  - Katman 2 (Sparse, $2 \le N_{\text{feas}} \le 5$): 4 / 4 accepted (`fixture_05`, `fixture_06`, `fixture_07`, `fixture_08`).
  - Katman 3 (Moderate, $6 \le N_{\text{feas}} \le 20$): 4 / 4 accepted (`fixture_09`, `fixture_10`, `fixture_11`, `fixture_12`).
- **Shortfall Slots:** 2 (Slot 2 and Slot 3).

---

## Artifacts

1. `experiments/task30b/generator.py`: Deterministic fixture generator and oracle validator.
2. `experiments/task30b/generator_audit.json`: Complete attempt-by-attempt audit log for all 12 slots (249 total attempts recorded).
3. `experiments/task30b/fixture_manifest.json`: Full metadata, parameters, qubit counts, and cryptographic digests for all fixtures.
4. `experiments/task30b/test_generator.py`: Classical unit tests verifying protocol integrity, seed vectors, reproducibility, and oracle validity.
5. `fixtures/task30b/`: Directory containing canonical JSON definitions for all accepted fixtures (`fixture_01`, `fixture_04`–`fixture_12`) and `sha256.json` manifest.
