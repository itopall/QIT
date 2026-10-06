# Handoff: Milestone M2 Formal Scientific Review and Closure

- Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
- Handoff Date: 2026-10-06
- Canonical Status: `ACCEPTED / COMPLETE / CLOSED`
- Governing Decisions: `DEC-0014` through `DEC-0021`
- Quantum Advantage Claim: **`NONE`**
- Next Gate: **`M3_REQUIRES_SCOPING`**

---

## 1. Milestone Summary and Key Results

Milestone M2 has completed its full experimental lifecycle and is formally closed. All nine stages met their pre-declared protocol and governance criteria:
1. **Multi-Instance Generalization**: Primary scientific question answered. The $p=1$ quantum policy demonstrated `WEAK_OUT_OF_SAMPLE_TRANSFER` (mean EVAL enrichment $0.185\times$, with $17/18$ instances sub-uniform).
2. **Classical Controls**: The classical heuristic baseline convincingly outperformed the quantum policy on feasibility ($100\%$ vs $11\%-35\%$) and optimum discovery ($65.6\%$ vs $<1\%$).
3. **Hardware Scaling**: Target execution on `ibm_fez` demonstrated that unmitigated QAOA preserved measurable signal at $N=3$ ($12$ qubits, $132$ CZs, $P(\text{opt})=0.000732$), but lost signal below detection limits at $N=4$ ($16$ qubits, $275$ CZs, $P(\text{opt})=0.000000$) due to $77.7\%$ subspace leakage.
4. **Audit and Provenance**: Result-time provenance was verified for all compliant jobs. Historical job `db2j7c42ljfc73d4ij4g` was not retried and remained excluded from canonical aggregation.

---

## 2. Milestone Disposition

- Milestone M2 is closed.
- Quantum Advantage Claim is permanently `NONE`.
- M3 is not active. Future work must await a formal milestone opening decision.
