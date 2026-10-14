# Task 29H — canonical fixed-angle transfer closure

Status: **ACCEPTED / CLOSED — TRANSFER OBSERVED (SYNTHETIC BENCHMARK ONLY)**. Evidence class: `IDEAL_STATEVECTOR`.

## Retained result

The unchanged `experiments/task29h/result.json` has SHA-256 `e6ee2f45a07de6bd9cffd8f63e0ec7f1c615cd6d836a5d4ed9c5528bbd7b906b`.
Evaluation used the frozen Task 29F fixed angles (p=1, γ=5π/8, β=15π/8) across the two frozen held-out fixtures:

- `heldout_alpha` (T=6, 15 qubits, mixer groups [7, 3, 2, 3], one-hot states=126, N_feas=1 `SPARSE_UNIQUE_WITNESS`):
  - P_F(QAOA) = **0.07013464435211526**
  - P_uniform = **1/126** (~0.00793651)
  - ΔP_F = **+0.06219813641560733** (8.837× enrichment)
  - Expected energy ⟨H_C⟩ = **1.413654651057764**
  - Quantum norm = **0.9999999999999915**, one-hot leakage = **2.82e-31**
  - Verdict: **TRANSFER_OBSERVED**

- `heldout_beta` (T=5, r_4=1, 15 qubits, mixer groups [6, 3, 4, 2], one-hot states=144, N_feas=10 `MODERATE_FEASIBLE`):
  - P_F(QAOA) = **0.2564429893906408**
  - P_uniform = **10/144** (~0.06944444)
  - ΔP_F = **+0.18699854494619636** (3.693× enrichment)
  - Expected energy ⟨H_C⟩ = **0.7804086958030282**
  - Quantum norm = **0.9999999999999937**, one-hot leakage = **1.02e-31**
  - Verdict: **TRANSFER_OBSERVED**

Both fixtures satisfy the transfer criterion (ΔP_F > 0).

## Protocol accounting and audit

**RESULT INTEGRITY: VALID. PROTOCOL COMPLIANCE: PERFECT (ZERO DEVIATIONS).**
The evaluation budget was strictly capped at 1 evaluation per fixture (total 2).
Reservations were committed durably to the SQLite budget ledger before statevector computation.
Final ledger state: `heldout_alpha`: 1/1, `heldout_beta`: 1/1. Total evaluations used: 2/2.
Zero failed evaluations, zero re-runs, zero parameter tuning, zero angle scans.
The 32,768-element complex statevector array was not written to disk; post-hoc amplitude re-summation is marked `NOT INDEPENDENTLY VERIFIED`. All scalar measurements are verified by unit tests in `experiments/task29h/test_result.py` and `test_budget.py` (4/4 PASS).

Scope: ideal statevector simulation on two synthetic parallel-machine scheduling instances with equal job execution times under calendar constraints.
No claim of general quantum advantage, hardware/QPU speedup, noise resilience, or universal scheduling superiority.
