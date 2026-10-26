# Canonical Scaling Matrix Benchmark

> [!IMPORTANT]
> **Fairness Disclosure:** Equal sample counts do not imply equal computational cost. Quantum simulation executes unitary matrix state operations, while random sampling uses pseudo-random Bernoulli operations. Classical repair adds branch-and-bound search time. Repaired candidates are classical projections and are never counted as native quantum or random successes.

**Solvers:** exact_reference, classical_heuristic, quantum_raw, quantum_repaired, random_raw, random_repaired  
**Slots:** SLOT-EVAL-N3-LOW-01, SLOT-EVAL-N3-MED-01, SLOT-EVAL-N4-LOW-01, SLOT-EVAL-N4-MED-01, SLOT-EVAL-N4-HIGH-01  
**Seed:** `20261001` | **Repeats:** 5 | **Shots:** 1024 | **Repair Limit:** 1000 nodes  
**Platform:** `Linux-6.8.0-138-generic-x86_64-with-glibc2.35`; Python `3.10.12`  

## Summary Matrix

| Slot | N | Qubits | Pressure | Exact Opt | Solver | Success | Budget | Req Shots | Act Shots | Cfg | Shots/Cfg | Raw Feas % | Rep Feas % | Best Obj | Median Obj | Gap (Abs) | Gap (Rel) | Sim/Samp (s) | Repair (s) | Wall (s) | Evidence Class |
|---|---:|---:|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | exact_reference | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 17.0000 | 17.0000 | 0.0000 | 0.0% | — | — | 0.0019 | VALIDATED_PROVEN_OPTIMAL |
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | classical_heuristic | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 17.0000 | 17.0000 | 0.0000 | 0.0% | — | — | 0.0020 | VALIDATED_FEASIBLE_HEURISTIC |
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | quantum_raw | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 0.0% | 20.0000 | 23.0000 | 6.0000 | 35.3% | 0.0623 | 0.0000 | 0.0665 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | quantum_repaired | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 100.0% | 17.0000 | 17.0000 | 0.0000 | 0.0% | 0.0640 | 0.0525 | 0.1327 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | random_raw | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 1.1% | 0.0% | 17.0000 | 21.0000 | 4.0000 | 23.5% | 0.0062 | 0.0000 | 0.0106 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N3-LOW-01 | 3 | 12 | LOW | 17 | random_repaired | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 1.1% | 100.0% | 17.0000 | 17.0000 | 0.0000 | 0.0% | 0.0062 | 0.0589 | 0.0829 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | exact_reference | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 5.0000 | 5.0000 | 0.0000 | 0.0% | — | — | 0.0020 | VALIDATED_PROVEN_OPTIMAL |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | classical_heuristic | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 5.0000 | 5.0000 | 0.0000 | 0.0% | — | — | 0.0022 | VALIDATED_FEASIBLE_HEURISTIC |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | quantum_raw | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 0.0% | 5.0000 | 16.0000 | 11.0000 | 220.0% | 0.0709 | 0.0000 | 0.0752 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | quantum_repaired | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 100.0% | 5.0000 | 5.0000 | 0.0000 | 0.0% | 0.0659 | 0.0594 | 0.1431 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | random_raw | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 1.0% | 0.0% | 5.0000 | 11.0000 | 6.0000 | 120.0% | 0.0062 | 0.0000 | 0.0106 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N3-MED-01 | 3 | 12 | MEDIUM | 5 | random_repaired | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 1.0% | 100.0% | 5.0000 | 5.0000 | 0.0000 | 0.0% | 0.0062 | 0.0578 | 0.0817 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | exact_reference | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 6.0000 | 6.0000 | 0.0000 | 0.0% | — | — | 0.0023 | VALIDATED_PROVEN_OPTIMAL |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | classical_heuristic | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 6.0000 | 6.0000 | 0.0000 | 0.0% | — | — | 0.0021 | VALIDATED_FEASIBLE_HEURISTIC |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | quantum_raw | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 0.0% | 10.0000 | 24.0000 | 18.0000 | 300.0% | 0.1369 | 0.0000 | 0.1432 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | quantum_repaired | 100% | MATCH | 1024 | 1024 | 4 | 256 | 1.1% | 100.0% | 6.0000 | 6.0000 | 0.0000 | 0.0% | 0.1339 | 0.1099 | 0.2638 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | random_raw | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.4% | 0.0% | 20.0000 | 31.0000 | 25.0000 | 416.7% | 0.0078 | 0.0000 | 0.0128 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-LOW-01 | 4 | 16 | LOW | 6 | random_repaired | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.4% | 100.0% | 6.0000 | 6.0000 | 0.0000 | 0.0% | 0.0079 | 0.1132 | 0.1425 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | exact_reference | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 11.0000 | 11.0000 | 0.0000 | 0.0% | — | — | 0.0021 | VALIDATED_PROVEN_OPTIMAL |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | classical_heuristic | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 11.0000 | 11.0000 | 0.0000 | 0.0% | — | — | 0.0023 | VALIDATED_FEASIBLE_HEURISTIC |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | quantum_raw | 100% | MATCH | 1024 | 1024 | 4 | 256 | 0.2% | 0.0% | 21.0000 | 41.0000 | 30.0000 | 272.7% | 0.1283 | 0.0000 | 0.1339 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | quantum_repaired | 100% | MATCH | 1024 | 1024 | 4 | 256 | 0.2% | 100.0% | 11.0000 | 11.0000 | 0.0000 | 0.0% | 0.1272 | 0.1021 | 0.2519 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | random_raw | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.2% | 0.0% | 20.0000 | 35.0000 | 24.0000 | 218.2% | 0.0078 | 0.0000 | 0.0129 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-MED-01 | 4 | 16 | MEDIUM | 11 | random_repaired | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.2% | 100.0% | 11.0000 | 11.0000 | 0.0000 | 0.0% | 0.0079 | 0.0983 | 0.1270 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | exact_reference | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 24.0000 | 24.0000 | 0.0000 | 0.0% | — | — | 0.0020 | VALIDATED_PROVEN_OPTIMAL |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | classical_heuristic | 100% | NOT_APPLICABLE | 1024 | — | — | 1024 | — | — | 24.0000 | 24.0000 | 0.0000 | 0.0% | — | — | 0.0022 | VALIDATED_FEASIBLE_HEURISTIC |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | quantum_raw | 100% | MATCH | 1024 | 1024 | 4 | 256 | 0.1% | 0.0% | 27.0000 | 37.0000 | 13.0000 | 54.2% | 0.1321 | 0.0000 | 0.1372 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | quantum_repaired | 100% | MATCH | 1024 | 1024 | 4 | 256 | 0.1% | 100.0% | 24.0000 | 24.0000 | 0.0000 | 0.0% | 0.1259 | 0.0958 | 0.2458 | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | random_raw | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.2% | 0.0% | 28.0000 | 33.0000 | 9.0000 | 37.5% | 0.0078 | 0.0000 | 0.0129 | VALIDATED_FEASIBLE_RANDOM_CONTROL |
| SLOT-EVAL-N4-HIGH-01 | 4 | 16 | HIGH | 24 | random_repaired | 100% | MATCH | 1024 | 1024 | 1 | 1024 | 0.2% | 100.0% | 24.0000 | 24.0000 | 0.0000 | 0.0% | 0.0078 | 0.0922 | 0.1216 | VALIDATED_FEASIBLE_RANDOM_CONTROL |

## Methodological Distinctions
- **Native Quantum Sampling (`quantum_raw`):** Raw measurements evaluated directly for feasibility without repair.
- **Quantum + Classical Repair (`quantum_repaired`):** Quantum measurements projected to feasibility via minimum Hamming distance search.
- **Uniform Random Sampling (`random_raw`):** Independent Bernoulli(0.5) sampling across logical assignment space.
- **Random + Classical Repair (`random_repaired`):** Uniform random bitstrings repaired via identical minimum Hamming distance repair operator.
- **Exact Reference (`exact_reference`):** Certified global optimum through exhaustive search space verification.
- **Classical Heuristic (`classical_heuristic`):** Deterministic greedy allocation heuristic.
