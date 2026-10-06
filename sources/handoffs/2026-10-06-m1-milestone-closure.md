# M1 milestone closure — main-orchestration adoption handoff

**Status:** Uncommitted candidate for canonical-adoption review. Canonical starting parent was `main` at `16687a435211e474b94bc300b483b6b74d8d203e`. Proposed verdict: `ACCEPT_M1_CLOSURE`, with `M1 = ACCEPTED / COMPLETE`, `REAL_QPU = ACCEPTED / CANONICAL`, `REAL_QPU provenance exception = ACCEPTED / DOCUMENTED`, and `Quantum Advantage Claim = NONE`.

## Decision sequence

1. `../decisions/DEC-0012-m1-real-qpu-provenance-disposition.md` records main orchestration's `ACCEPT_WITH_DOCUMENTED_PROVENANCE_EXCEPTION`. The original full primitive result and per-job calibration timestamp were **not** retained at execution. Later read-only recovery of the same 12 jobs is labeled `POST_EXECUTION_PROVENANCE_RECOVERY`; historical properties do not prove exact per-job calibration. The exception is M1-specific and permanent disclosure is required.
2. `../decisions/DEC-0013-m1-milestone-closure.md` re-audits the original M1 contract and proposes `ACCEPT_M1_CLOSURE`. The frozen statistical reporting gap is resolved by the offline `../experiments/m1-real-qpu/CLOSURE_REWORK.md` package; the two original-retention deviations remain explicitly classified as `NOT_ORIGINALLY_SATISFIED / AUTHORITY_EXCEPTION_ACCEPTED`.
3. The accepted REAL_QPU evidence remains in DEC-0011 and `../experiments/m1-real-qpu/`; no original result, job, count, QASM, freeze or earlier decision was rewritten.

## Bounded M1 outcome

The one-instance path runs from exact enumeration through abstract/gate-level ideal validation, a locked parameter point, finite-shot ideal sampling, static target compilation, frozen modeled noise, and 12×256 physical observations on `ibm_fez`. The pre-frozen exploratory optimum-enrichment signal persisted on that hardware campaign. It was **not** required for technical acceptance. This does not establish quantum advantage, speedup, scaling, classical inferiority, end-to-end cost benefit or production superiority. Scope: one four-state instance, three feasible states, two active physical qubits, one backend, one hardware campaign and 3,072 physical shots.

## Review and next gate

Review the DEC-0012/0013 candidates, `../experiments/m1-real-qpu/CLOSURE_REWORK.md`, `../experiments/m1-real-qpu/closure_rework_statistics.json`, `../experiments/m1-real-qpu/closure_rework_provider_recovery.json`, and the minimal state/README updates together. Upon adoption, the next project-level gate is **`NEXT_MILESTONE_REQUIRES_SCOPING`**; there is no canonical M2 scope to execute. This handoff authorizes no new hardware or simulation campaign, and no push or commit was performed in preparing it.
