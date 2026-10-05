# M1 IDEAL_SHOTS candidate evidence

Status: `ACCEPTED` by main orchestration review; canonical adoption prepared for final review. Evidence class: `IDEAL_SHOTS`; run ID: `m1-ideal-shots-2026-10-05-v1`. M1 remains `IN_PROGRESS`.

## Canonical inputs and frozen contract

Preflight found clean `main`, local HEAD = `origin/main` = remote main = `c4f06b07933b493e1d47459a8991e97cc5fb65a9`, zero unpushed commits. Benchmark config canonical digest `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`; protocol raw SHA-256 `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884`; instance digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`. Accepted gate-level source SHA-256 `139e79d04a8bb05083c0cec86852252198935beee0f372c8dd5bce3539161514`. Accepted Parameter Lock canonical digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` was recomputed before sampling.

Locked Grid Index 11: γ=`pi/2`=`1.5707963267948966`; β=`pi/(4*sqrt(2))`=`0.5553603672697958`. Accepted ideal `P(00,01,10,11)=(0.09763107293781756,0.6178511301977578,0.28451779686442463,0)`; `P(feasible)=1`. No parameter selection was performed here.

Frozen campaign: one locked point; seeds `2026100501` through `2026100512` inclusive; 12 independent simulator calls × 256 completed shots = 3,072. Raw counts, canonical counts, feasible/improving/optimum/leakage/decode-error rates, feasible conditional objective, best feasible objective, Wilson 95% intervals, per-run variation, pooled counts, and the 10,000-resample fixed-seed cluster bootstrap are recorded. The theoretical uniform-feasible control follows `F={00,01,10}`. Pipeline correctness and complete provenance are technical validity criteria; the protocol sets no `IDEAL_SHOTS` quality threshold. The QPU-specific 1/3 dual-interval optimization signal is not an IDEAL_SHOTS acceptance criterion.

## Method and bit order

Environment: Python 3.10.12, Qiskit 2.5.2, Qiskit Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3. `qiskit_aer.AerSimulator(method="statevector", noise_model=None)` ran the accepted measured logical circuit in 12 separate `run` calls, each with its frozen `seed_simulator`. `Result.get_counts(0)` supplied unmodified provider counts. No backend target, hardware layout, noise model, account, network, or IBM job was used. The measured circuit QASM3 SHA-256 is `f02962b01a17a3dcc81708fd64dfcab9d5c6a34e69cc0bfb9ac02aacf6e9087a`.

The accepted circuit has two logical qubits, two classical bits, and measurements q0→c0, q1→c1. Qiskit's single two-bit register displays `c1c0`, hence its raw `00,01,10,11` keys map identically to canonical `b1b0`. q1=b1=x_A and q0=b0=x_B, so raw `01` decodes to `(x_A,x_B)=(0,1)` and is the unique optimum. Four synthetic Qiskit `Counts` formatter vectors, the accepted adapter, and the independent `one_item_validator_v1` checked all mappings; a reversed `c0c1` manifest is asserted to fail. The pre-sampling gate-level statevector matched every locked probability within `1e-12`; its computed `P(11)` was `5.54e-35` numerical residue.

## All frozen repeats

Each row has 256 completed shots, `P(feasible)=1`, `P(improving)=P(optimum)`, best feasible objective 1, and zero `11`/decode errors. `E[f|F]` is in cost points.

| Seed | n00 | n01 | n10 | n11 | P(optimum) | P(optimum) − ideal | E[f\|F] |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026100501 | 21 | 169 | 66 | 0 | 0.660156 | +0.042305 | 1.503906 |
| 2026100502 | 23 | 163 | 70 | 0 | 0.636719 | +0.018868 | 1.542969 |
| 2026100503 | 23 | 162 | 71 | 0 | 0.632812 | +0.014961 | 1.546875 |
| 2026100504 | 23 | 163 | 70 | 0 | 0.636719 | +0.018868 | 1.542969 |
| 2026100505 | 34 | 151 | 71 | 0 | 0.589844 | −0.028007 | 1.675781 |
| 2026100506 | 22 | 167 | 67 | 0 | 0.652344 | +0.034493 | 1.519531 |
| 2026100507 | 25 | 164 | 67 | 0 | 0.640625 | +0.022774 | 1.554688 |
| 2026100508 | 26 | 157 | 73 | 0 | 0.613281 | −0.004570 | 1.589844 |
| 2026100509 | 22 | 157 | 77 | 0 | 0.613281 | −0.004570 | 1.558594 |
| 2026100510 | 19 | 168 | 69 | 0 | 0.656250 | +0.038399 | 1.492188 |
| 2026100511 | 20 | 166 | 70 | 0 | 0.648438 | +0.030586 | 1.507812 |
| 2026100512 | 34 | 160 | 62 | 0 | 0.625000 | +0.007149 | 1.640625 |

No repeat was discarded, replaced, or added. Per-seed raw provider counts, exact probabilities and Wilson intervals are in `per_seed_results.json`.

## Aggregate and comparisons

Pooled `(n00,n01,n10,n11)=(292,1947,833,0)` and `n_decode_error=0`; total 3,072. Pooled `P(00,01,10,11)=(0.0950520833,0.6337890625,0.2711588542,0)`. Pooled `P(feasible)=1`, `P(optimum)=P(improving)=0.6337890625`, `E[f|F]=1.5563151042`. Pooled Wilson 95% interval for optimum rate: `[0.6165954843,0.6506484588]`; for feasibility: `[0.9987510869,1]`. The zero `11` count has a positive Wilson upper bound in the machine-readable record; it is not an exact statistical claim of zero leakage.

Across the 12 per-seed optimum estimates: mean `0.6337890625`, median `0.63671875`, min `0.58984375`, max `0.66015625`, sample SD `0.0206111271`; repeat-mean t interval `[0.6206933771,0.6468847479]`. Mean per-seed and pooled estimates coincide because every run has 256 shots; they are stored separately. Feasibility mean/min are 1 with no violations. Per-seed expected objective: mean `1.5563151042`, median `1.544921875`, min `1.4921875`, max `1.67578125`, sample SD `0.0552039920`. Its frozen cluster-bootstrap interval is `[1.5286458333,1.5888671875]` (seed `2026100701`, 10,000 count-vector resamples, zero undefined resamples). Optimum was seen in 12/12 repeats.

The pooled optimum rate exceeds the accepted ideal statevector `0.6178511301977578` by `0.0159379323` absolute; the per-seed deviations are listed above and in `ideal_shots.json`. This is finite-sampling variation, not a revised ideal parameter estimate. The theoretical uniform-feasible baseline has `P(optimum)=P(improving)=1/3`, `P(feasible)=1`, and `E[f|F]=7/3`. The sampled pooled optimum enrichment is `+0.3004557292` absolute and `1.9013671875×` the theoretical baseline; sampled conditional objective is `0.7770182292` cost points lower. These are distribution comparisons, not quantum advantage or runtime comparisons.

## Frozen criteria

| Criterion | Outcome | Evidence |
|---|---|---|
| Canonical config, Parameter Lock, accepted circuit, instance and source digest | PASS | Preflight and replay assertions |
| Locked single point, 12 exact seeds, 256 counts each, 3,072 total | PASS | All 12 rows and replay |
| q0/q1 to c0/c1, canonical `b1b0`, independent Validator and exact objective | PASS | Four synthetic vectors, mapping and validator assertions |
| Raw-count totals, all repeats retained, no postselection/repair | PASS | Per-seed provider counts and totals |
| Ideal/noiseless semantics and `11` feasibility investigation | PASS | Noise model absent; zero observed `11` |
| Required distributions, per-run/pooled rates, Wilson intervals, run variation and bootstrap interval | PASS | Machine-readable records |
| Offline, bit-exact repeat with immutable input/digest checks | PASS | `reproduce.stdout.txt` |
| Hardware execution success and QPU optimization-signal threshold | NOT_APPLICABLE | IDEAL_SHOTS has no QPU jobs |
| NOISE_MODEL, TRANSPILED_RESOURCE, REAL_QPU comparisons | NOT_APPLICABLE | Separate evidence classes; no new data from those classes |

Campaign disposition is `VALID` under the frozen protocol; scientific quality is reported regardless of sign. The accepted `TRANSPILED_RESOURCE` record remains a separate canonical gate and was not used as the sampled circuit.

## Reproduction and provenance

From repository root, offline: `python3 sources/experiments/m1-ideal-shots/reproduce.py`. It rechecks canonical input digests, locked parameters, accepted circuit, bit mapping, all 12 exact seeded raw/canonical counts, aggregate statistics, and canonical evidence digests. `python3 sources/experiments/m1-ideal-shots/reproduce.py --generate` regenerates the candidate machine-readable artifacts; it does not edit accepted inputs. The exact-count replay passed with the recorded toolchain. Canonical JSON is sorted-key, compact separators, ASCII-escaped, UTF-8, no trailing newline in hashed bytes (`qit-m1-benchmark-json-v1`); digest covers the `payload` only.

- Per-seed payload digest: `cf3e16524fba7a6efdf7cc8548a6d45466743bbe2d5473637f6e844bcd78782a`.
- Final IDEAL_SHOTS payload digest: `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`.
- Input config/lock/protocol digests are recorded above and in `ideal_shots.json`.
- `environment.json` records package versions, UTC execution timestamp and raw artifact SHA-256 values.

`environment.json` recorded artifact generation at `2026-10-05T18:20:48.758066Z`, after the 12 simulator calls and JSON writes. It is an upper bound on sampling time, not a start-of-execution timestamp. The Parameter Lock's `created_at_utc=2026-10-05T18:45:00Z` is fixed serialization metadata: the byte-identical lock file was committed at `2026-10-05T16:37:13Z` and the local remote-tracking reflog records its push at `16:37:31Z`. Thus the embedded `18:45` label cannot be its physical creation or adoption time. The candidate generator loaded and verified that lock digest before calling the simulator, and the generated result payload already binds the digest. The chronology and evidence limitations are recorded in `PROVENANCE_TIMESTAMP_REWORK.md`. The environment supports exact replay under these pinned versions; other Aer versions may use different seeded RNG semantics.

This evidence supports the finite-shot behavior of the accepted logical circuit under the specified ideal Aer simulator and frozen seeds. It does not establish noise resilience, target-transpiled shot behavior, hardware performance, speedup, or quantum advantage.
