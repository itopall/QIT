# DEC-0021 — Milestone M2 Formal Scientific Review and Milestone Closure

- Status: **`M2_ACCEPTED_COMPLETE`**
- Decision Date: 2026-10-06
- Scope: Closure of Milestone M2 (`Multi-Instance Generalization and Scaling Characterization`)
- Quantum Advantage Claim: **`NONE`**
- Immediate Next Gate: **`M3_REQUIRES_SCOPING`** (M3 is not active)

---

## 1. Context and Authority

Milestone M2 was opened under `DEC-0014` and `DEC-0015` to evaluate whether the M1-validated quantum optimization kernel generalizes across controlled combinatorial instances, constraint pressure bands, and scales relative to strong classical controls.

With the completion of Stage 9 REAL_QPU validation (`DEC-0020`), all nine experimental stages have concluded in compliance with platform governance.

---

## 2. Milestone Evaluation and Verdict

1. **Multi-Instance Generalization**:
   - The frozen global parameter policy `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV` ($p=1, \gamma=0.7, \beta=0.3$) was evaluated on 18 out-of-sample EVAL instances without post-hoc retuning.
   - Empirical outcome: `WEAK_OUT_OF_SAMPLE_TRANSFER`. Mean EVAL statevector $P(\text{opt}) = 0.00237$; mean enrichment $= 0.185\times$. In 17/18 instances, enrichment fell below uniform random feasible sampling.
2. **Classical Controls**:
   - `CLASSICAL_EXACT` ground truth was verified for 100% of catalog instances.
   - `CLASSICAL_HEURISTIC` (Policy A with budget $K \le 64$) vastly outperformed the $p=1$ quantum policy across all metrics ($65.6\%$ optimum hit rate vs $<1\%$ for quantum).
3. **Compilation and Scaling**:
   - Target resource scaling on IBM Heron r2 demonstrated heavy routing overhead ($132$ CZs at $N=3 \to 665$ CZs at $N=6$).
4. **Hardware Validation**:
   - Free Open plan execution on `ibm_fez` evaluated the two anchor slots:
     - `SLOT-EVAL-N3-MED-01` ($4,096$ compliant shots): $P(\text{opt}) = 0.000732$, $47.2\%$ leakage (`DEGRADED_BUT_MEASURABLE_SIGNAL`).
     - `SLOT-EVAL-N4-MED-01` ($5,120$ compliant shots): $P(\text{opt}) = 0.000000$, $77.7\%$ leakage (`FAILED_TO_PRESERVE_USEFUL_SIGNAL`).
   - Historical job `db2j7c42ljfc73d4ij4g` remained permanently classified as noncanonical `POST_EXECUTION_PROVENANCE_RECOVERY` and strictly excluded from canonical aggregate.
5. **Advantage Assessment**:
   - Quantum Advantage Claim: strictly `NONE`.
   - Quantum Speedup: strictly `NONE`.

**Verdict**: Milestone M2 is formally accepted as **COMPLETE / CLOSED**.

---

## 3. Preservation of Negative Results

M2 negative results are preserved as first-class scientific outcomes:
- Weak transfer of fixed-depth variational parameters across problem instances.
- Failure of unmitigated quantum circuits to match basic classical random search heuristics.
- Rapid escalation of physical subspace leakage with circuit depth.
- Signal extinction on hardware at $N=4$ ($16$ qubits, $275$ CZs).

---

## 4. Next Milestone Disposition

- Milestone M2 is closed.
- Milestone M3 is **NOT ACTIVE**.
- The next governance gate is set to **`M3_REQUIRES_SCOPING`**.
- Decomposition, error mitigation, and encoding redesign remain parked pending formal M3 scoping.
