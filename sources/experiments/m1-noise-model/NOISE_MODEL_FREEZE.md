# M1 NOISE_MODEL Definition & Freeze Record

Status: `ACCEPTED` by main orchestration review; canonical adoption prepared for final review. Evidence class: `NOISE_MODEL` definition and freeze; execution status: `NOT_STARTED`. This package defines a future campaign; it contains no noisy counts or `NOISE_MODEL` result. M1 remains `IN_PROGRESS`.

## Authority and pre-result boundary

The accepted Benchmark Protocol/Config require a single locked point, frozen model/snapshot and its device source/date/channel parameters, simulator/seed provenance, and 12 independent runs of 256 completed shots using decimal seeds 2026100601–2026100612. They require raw counts, independent decode/Validator/evaluator, distributions and uncertainty, retention of every run, and class-separated comparisons. They do not prescribe an exact noise-construction algorithm, backend name, or a noise-quality threshold. The QPU-only dual-interval `P(optimum)>1/3` optimization-signal rule is not a NOISE_MODEL acceptance criterion. Pipeline validity requires correct provenance, mapping, complete counts, prescribed metrics, and no postselection or repair. Unfavorable results remain valid evidence.

This freeze chooses the already accepted `ibm_fez` snapshot and accepted physical target-transpiled circuit. No live metadata was retrieved, no newer calibration was considered, and no simulation result informed the choices. The immutable upstream digests and the complete machine contract are in `noise_model_config.json`.

## Source and sufficiency

Accepted full target digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`. Calibration timestamp: `2026-10-05T16:10:46Z`; retrieval timestamp: `2026-10-05T16:45:00Z`. The normalized relevant subset in `noise_source_snapshot.json` has canonical digest `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`. The full accepted snapshot is retained separately and checked against this subset. Both permit offline reconstruction without credentials, network, or Runtime.

Available for physical qubits 0/1: T1 = `5.1105201748827225e-05` / `0.0001469404605865436` s; T2 = `5.2631163694778494e-05` / `0.00018177067963699527` s; asymmetric readout `P(meas1|prep0) = 0.004638671875` / `0.014404296875` and `P(meas0|prep1) = 0.02978515625` / `0.03125`; summary readout errors `0.0172119140625` / `0.0228271484375`. Native `sx` and `x` each have duration 24 ns and per-qubit errors `0.0014779174538231247` / `0.00028315664207474245`. `cz` on (0,1) and (1,0) has duration 68 ns and error `0.006304869523336698`. `rz` duration/error are zero. Measurement instruction duration is `1.66e-6` s on each qubit; the qubit-property `readout_length_seconds` is `1.66e-15` s, inconsistent with that instruction duration. It is retained but unused. Qubit frequency is absent. Qubit 0 has an `init_error`; qubit 1's is null. No independent crosstalk, correlated readout, leakage, or scheduled idle calibration is supplied.

## Circuit and construction

Input is the accepted target-transpiled QASM, byte SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`, bound to the accepted target, transpiler configuration and resource result digests. Its qreg is 156-wide, but all operations act only on physical 0/1. Future execution must parse this exact QASM, copy its operations in order to a two-qubit circuit with the same indices and c0/c1, and perform **no new transpilation**. This computational compaction is checked against the original operation sequence. Observed accepted mapping: q0→physical 0→c0; q1→physical 1→c1; 14 CZ; 0 SWAP; measured depth 69. The physical CZ instructions present in the QASM retain their original qarg order. Canonical counts display `c1c0=b₁b₀`; raw `01` is `(x_A,x_B)=(0,1)`, unique optimum. Reversal maps it to incumbent `10` and fails the synthetic mapping assertion.

Pinned construction: Qiskit 2.5.2, Qiskit Aer 0.17.2; `NoiseModel`, `depolarizing_error`, `thermal_relaxation_error`, `ReadoutError`, and `average_gate_fidelity`. For each used `sx`, `x`, and `cz` instruction/qargs, construct zero-temperature relaxation over its recorded duration and each participating qubit's T1/T2. Use `min(T2,2*T1)` if needed. The 1Q relaxation channels are combined in QASM qarg order using Aer `expand`. Treat the reported instruction error `e` as total average gate infidelity. If `e` exceeds relaxation infidelity, solve for depolarizing strength `p=d*(e-(1-F_relax))/(d*F_relax-1)`, with dimension `d=2^n`, clamp `e` to at most `d/(d+1)` and `p` to `[0,4^n/(4^n-1)]`, then use `depolarizing_error(p,n).compose(relax)`. Otherwise use relaxation alone. This matches Aer 0.17.2's device-style fidelity adjustment and composition order; it avoids counting the full reported gate error again on top of relaxation. Input durations and T1/T2 are all seconds; no conversion is applied. For missing consumed values, validation fails with no interpolation or live fallback.

Use a separate asymmetric `ReadoutError([[1-p01,p01],[p10,1-p10]])` on each measured qubit. No thermal channel is attached to measurement: the assignment calibration summarizes the readout operation, and no independent measurement relaxation characterization exists. The recorded 1.66 µs instruction duration is preserved as source provenance. A zero-duration/error `rz` is ideal. This is a calibrated approximate **model**, not actual device behavior.

| Component | Decision | Reason |
|---|---|---|
| 1Q `sx`/`x` instruction error | INCLUDED | Per-qubit error and duration retained. |
| 2Q `cz` instruction error | INCLUDED | Pair-specific error and duration retained. |
| Gate thermal relaxation | INCLUDED | T1/T2 and gate durations retained. |
| Asymmetric readout assignment | INCLUDED | Both directional probabilities retained for each qubit. |
| `rz` stochastic error | EXCLUDED | Virtual instruction duration and error are zero. |
| Measurement thermal relaxation | EXCLUDED | No independent calibration; avoid double counting readout. |
| Reset error | EXCLUDED | Saved circuit contains no reset. |
| Preparation `init_error` | EXCLUDED | No separate calibrated initialization instruction in saved circuit; one value is missing. |
| Idle relaxation | EXCLUDED | No scheduled idle intervals in accepted QASM. |
| Crosstalk, leakage, correlated readout | EXCLUDED | No corresponding retained calibration fields. |
| Nonzero thermal excitation | EXCLUDED | Frozen zero-temperature approximation; qubit frequencies absent. |

## Sampling and analysis to execute later

Exactly 12 separate `AerSimulator(method="density_matrix", noise_model=frozen_model)` run calls, each `shots=256` and `seed_simulator` equal to the corresponding frozen decimal seed. Total 3,072 completed observations. Pin the same Aer version for exact RNG replay. The accepted transpiler seed `20261005` describes the already saved QASM and is irrelevant to the later sampling call. Preserve provider raw counts, canonical counts, statuses, completed-shot totals, failed/partial runs and retry links. No additional primary seed, replacement, postselection, or favorable-run discard.

For each run and pooled counts, let `N=n00+n01+n10+n11+ne`; include decode errors in N. Report raw distribution and `P(feasible)=(n00+n01+n10)/N`, `P(improving)=P(optimum)=n01/N`, leakage `n11/N`, decode-error `ne/N`, best feasible objective, and `E[f|F]=(4n00+n01+2n10)/(n00+n01+n10)` where defined. With no feasible count, objective is null; with N=0, rates are null. Also report best gap from optimum 1, occurrence of optimum per run, and time to first feasible if measurable. Apply independent `one_item_validator_v1` and `linear_int_v1`; `11` is infeasible and never repaired.

Report pooled and per-run 95% Wilson intervals with `z=1.9599639845`; per-run mean, sample SD (`ddof=1`), min/max, chronological order and clipped `t(0.975,11)` interval; and the feasible-conditional objective's 10,000-resample cluster bootstrap of 12 count vectors with replacement, seed 2026100701, percentile 2.5/97.5, null when more than 5% of draws have zero feasible denominator. Best objective has no CI. Compare class-labeled proportions and objective to accepted ideal statevector (`Popt=0.6178511301977578`), accepted IDEAL_SHOTS (`Popt=0.6337890625`, counts 292/1947/833/0) and exact uniform-feasible (`Popt=1/3`, `Pfeasible=1`, `E[f|F]=7/3`). Noise minus ideal statevector uses a fixed exact reference and noise run interval; noise minus IDEAL_SHOTS uses independent repeat means and a Welch interval. Show deltas and ratios where denominators permit. These are model-predicted differences, never hardware degradation or fidelity measurements.

Technical disposition follows the frozen protocol: `INVALID` for integrity/contract failures, `BLOCKED` for unmet prerequisites before execution, `FAIL` for operational failure without reliable primary counts, `VALID` for complete compliant data regardless of quality. There is **no NOISE_MODEL quality threshold**. The QPU-specific optimization signal is not applied here.

## Digest and validation

Canonical JSON SHA-256 uses sorted keys, compact separators, ASCII escapes, UTF-8, no trailing newline in the hashed bytes, and no NaN/Infinity (`qit-m1-benchmark-json-v1` convention). Source subset digest is above; config/freeze digest is `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4`. `validate_freeze.py` verifies canonical upstream digests, exact source subset, pinned versions, exact QASM and circuit resources, mapping and reversed-bit failure, campaign seeds/totals/metrics, and constructs the model offline. It does not call `AerSimulator.run` or generate a final count.
