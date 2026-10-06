# M2 Stage 6 — EVAL Unlock and Simulation

Status: COMPLETE / EVAL_EVIDENCE_READY
Date: 2026-10-06
Stage 5 commit: `a93a8e1d5e96141554c689ff428a54a76cd50c45`
Manifest digest: `3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`
Policy: `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`, p=1, gamma=0.7, beta=0.3. No policy tuning or hardware execution.

## Executed set

Exactly 18 catalog `EVAL` slots were executed. The 3 catalog `SCALING` slots were excluded by the Stage 6 EVAL contract.

Slot IDs: `SLOT-EVAL-N3-LOW-01`, `SLOT-EVAL-N3-LOW-02`, `SLOT-EVAL-N3-MED-01`, `SLOT-EVAL-N3-MED-02`, `SLOT-EVAL-N4-HIGH-01`, `SLOT-EVAL-N4-HIGH-02`, `SLOT-EVAL-N4-LOW-01`, `SLOT-EVAL-N4-LOW-02`, `SLOT-EVAL-N4-MED-01`, `SLOT-EVAL-N4-MED-02`, `SLOT-EVAL-N5-HIGH-01`, `SLOT-EVAL-N5-HIGH-02`, `SLOT-EVAL-N5-LOW-01`, `SLOT-EVAL-N5-LOW-02`, `SLOT-EVAL-N5-MED-01`, `SLOT-EVAL-N5-MED-02`, `SLOT-EVAL-N6-HIGH-01`, `SLOT-EVAL-N6-HIGH-02`.

## Instance results

Exact results match every frozen catalog objective, assignment, degeneracy, and feasible fraction. Heuristic rows summarize five frozen seeded trials; full trials, independent shot counts, and compilation data are in class-specific JSON files.

| Slot | N | Band | Exact f* | phi_F | Heur hit | Heur mean gap | SV P(F) | SV P(opt) | Enrich | SV E[f|F] | Shot opt/5120 | CZ | 2Q depth |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SLOT-EVAL-N3-LOW-01 | 3 | LOW | 17 | 0.6719 | 0.60 | 0.60 | 0.6275 | 0.00185691 | 0.080 | 28.50 | 7 | 137 | 69 |
| SLOT-EVAL-N3-LOW-02 | 3 | LOW | 7 | 0.6719 | 0.40 | 1.80 | 0.7006 | 0.01464835 | 0.630 | 19.91 | 69 | 137 | 69 |
| SLOT-EVAL-N3-MED-01 | 3 | MEDIUM | 5 | 0.5312 | 0.40 | 3.80 | 0.6434 | 0.00144702 | 0.049 | 21.93 | 9 | 132 | 65 |
| SLOT-EVAL-N3-MED-02 | 3 | MEDIUM | 10 | 0.5312 | 0.00 | 3.40 | 0.5692 | 0.01437644 | 0.489 | 21.14 | 71 | 132 | 65 |
| SLOT-EVAL-N4-HIGH-01 | 4 | HIGH | 24 | 0.2852 | 0.40 | 2.20 | 0.2352 | 0.00115397 | 0.084 | 34.29 | 8 | 230 | 71 |
| SLOT-EVAL-N4-HIGH-02 | 4 | HIGH | 18 | 0.2852 | 0.40 | 3.00 | 0.1847 | 0.00053533 | 0.039 | 31.40 | 3 | 230 | 71 |
| SLOT-EVAL-N4-LOW-01 | 4 | LOW | 6 | 0.8477 | 1.00 | 0.00 | 0.9090 | 0.00481250 | 1.044 | 32.43 | 23 | 302 | 147 |
| SLOT-EVAL-N4-LOW-02 | 4 | LOW | 11 | 0.8477 | 1.00 | 0.00 | 0.8127 | 0.00132699 | 0.288 | 26.48 | 8 | 302 | 147 |
| SLOT-EVAL-N4-MED-01 | 4 | MEDIUM | 11 | 0.4492 | 0.60 | 2.40 | 0.5045 | 0.00050757 | 0.058 | 32.99 | 1 | 275 | 89 |
| SLOT-EVAL-N4-MED-02 | 4 | MEDIUM | 11 | 0.4492 | 0.40 | 1.80 | 0.3447 | 0.00111744 | 0.129 | 27.95 | 4 | 275 | 89 |
| SLOT-EVAL-N5-HIGH-01 | 5 | HIGH | 32 | 0.1328 | 0.80 | 0.80 | 0.1388 | 0.00021244 | 0.029 | 46.95 | 1 | 370 | 119 |
| SLOT-EVAL-N5-HIGH-02 | 5 | HIGH | 29 | 0.1328 | 1.00 | 0.00 | 0.0844 | 0.00003670 | 0.005 | 44.19 | 0 | 370 | 119 |
| SLOT-EVAL-N5-LOW-01 | 5 | LOW | 19 | 0.7773 | 1.00 | 0.00 | 0.7262 | 0.00007015 | 0.056 | 42.10 | 0 | 571 | 177 |
| SLOT-EVAL-N5-LOW-02 | 5 | LOW | 16 | 0.7773 | 1.00 | 0.00 | 0.8215 | 0.00016212 | 0.129 | 42.42 | 0 | 571 | 177 |
| SLOT-EVAL-N5-MED-01 | 5 | MEDIUM | 20 | 0.4453 | 0.80 | 0.60 | 0.4740 | 0.00000710 | 0.003 | 43.61 | 0 | 489 | 166 |
| SLOT-EVAL-N5-MED-02 | 5 | MEDIUM | 13 | 0.4453 | 0.60 | 1.20 | 0.3215 | 0.00016134 | 0.074 | 38.35 | 2 | 489 | 166 |
| SLOT-EVAL-N6-HIGH-01 | 6 | HIGH | 36 | 0.1328 | 0.40 | 0.80 | 0.1357 | 0.00012068 | 0.066 | 55.73 | 0 | 665 | 252 |
| SLOT-EVAL-N6-HIGH-02 | 6 | HIGH | 32 | 0.1328 | 1.00 | 0.00 | 0.1581 | 0.00016028 | 0.087 | 53.97 | 0 | 665 | 252 |

## Generalization by N

| N | Count | Mean P(F) | Mean P(opt) | Mean enrichment | Mean E[f|F] | Heur hit | Heur gap | Mean CZ | Mean 2Q depth |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 4 | 0.6352 | 0.00808218 | 0.312 | 22.87 | 0.350 | 2.40 | 134.5 | 67.0 |
| 4 | 6 | 0.4985 | 0.00157563 | 0.274 | 30.92 | 0.633 | 1.57 | 269.0 | 102.3 |
| 5 | 6 | 0.4277 | 0.00010831 | 0.049 | 42.94 | 0.867 | 0.43 | 476.7 | 154.0 |
| 6 | 2 | 0.1469 | 0.00014048 | 0.076 | 54.85 | 0.700 | 0.40 | 665.0 | 252.0 |

## Generalization by pressure

| Band | Count | Mean P(F) | Mean P(opt) | Mean enrichment | Mean E[f|F] | Heur hit | Heur gap | Mean CZ | Mean 2Q depth |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| HIGH | 6 | 0.1561 | 0.00036990 | 0.052 | 44.42 | 0.667 | 1.13 | 421.7 | 147.3 |
| LOW | 6 | 0.7663 | 0.00381284 | 0.371 | 31.97 | 0.833 | 0.40 | 336.7 | 131.0 |
| MEDIUM | 6 | 0.4762 | 0.00293615 | 0.134 | 30.99 | 0.467 | 2.20 | 298.7 | 106.7 |

## Interpretation and boundaries

- **Weak transfer at this frozen pair.** Mean EVAL statevector P(optimum) is 0.0023729625 versus 0.0090159208 on the four DEV slots at the same pair; mean enrichment is 0.18548 versus 0.47480. These sets have different N/pressure composition, so this is descriptive, not a matched causal estimate.
- Only `SLOT-EVAL-N4-LOW-01` exceeds 1× uniform-feasible enrichment (1.0443×). Strongest remaining cases by enrichment are `SLOT-EVAL-N3-LOW-02` (0.6299×) and `SLOT-EVAL-N3-MED-02` (0.4888×).
- Weakest are `SLOT-EVAL-N5-MED-01` (0.00324×; statevector P(optimum)=0.00000710) and `SLOT-EVAL-N5-HIGH-02` (0.00499×; P(optimum)=0.00003670). All 18 statevector optimum probabilities are positive; none is exactly zero.
- Six instances have zero optimum counts in 5120 ideal shots; 49 of 90 seed trials have zero optimum counts. Zero observed counts do not imply zero underlying probability. The frozen budget was unchanged.
- Mean P(feasible) is 0.7663 in LOW, 0.4762 in MEDIUM, and 0.1561 in HIGH. Mean P(optimum) and enrichment also tend to be lower in HIGH, but pressure groups differ in N composition.
- Mean P(optimum) falls from 0.00808 at N=3 to 0.00158 at N=4 and 0.000108 at N=5; N=6 is 0.000140 on HIGH slots only. Mean routed CZ rises from 134.5 at N=3 to 665 at N=6; mean two-qubit depth rises from 67 to 252.
- The classical heuristic reaches the exact optimum in 65.6% of seeded EVAL trials overall, with mean objective gap 1.24. These are solution-quality measures under fixed evaluations, not a speedup comparison.
- All ideal statevectors are normalized with independent one-hot structural validity checks. All shot samples are independently decoded and feasibility-validated. All target compilations succeeded; native CZ counts and depths are measured at the actual frozen pair. Native SWAP counts are zero; routing overhead appears in CZ counts.
- Noise model and REAL_QPU were not executed. The two preselected hardware slots remain metadata only. No quantum advantage or speedup is claimed. The QOE contract is descriptive and has no post-hoc binary threshold.

## Evidence and reproducibility

Class-separated JSON: `classical_exact.json`, `classical_heuristic.json`, `ideal_statevector.json`, `ideal_shots.json`, `transpiled_resource.json`; grouped analysis: `generalization_analysis.json`. Each class artifact records frozen policy ID, Stage 5 commit, manifest digest, configuration, software metadata, target/simulator metadata, and deterministic payload digest (wall-clock telemetry excluded from digest). Shot JSON retains every seed’s raw bitstring counts. Transpiled resource JSON identifies the frozen Heron snapshot digest.

Next gate: `STAGE_7_REAL_QPU_READINESS_PENDING`. REAL_QPU execution remains prohibited pending the separate Stage 8 explicit approval.
