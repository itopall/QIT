# M1 REAL_QPU closure rework — offline statistics and provenance reconciliation

Status: **reviewed closure-rework evidence candidate**. Main orchestration subsequently issued the bounded authority disposition recorded in `../../decisions/DEC-0012-m1-real-qpu-provenance-disposition.md`; M1 closure is assessed separately in DEC-0013. `REAL_QPU` remains ACCEPTED/CANONICAL; Quantum Advantage Claim = NONE. No accepted evidence payload was changed. All calculations below use the 12 retained primary jobs and the accepted ideal/noise artifacts.

## Frozen requirement matrix

| Requirement | Canonical source | At canonical HEAD? | Missing item and remediation |
|---|---|---|---|
| Each 256-shot repeat's rates and 95% Wilson score intervals (`z=1.9599639845`), including zero-count positive upper bound | `../../QIT_M1_BENCHMARK_PROTOCOL.md` §6; `real_qpu_execution_config.json` `statistics` | Rates yes; per-job Wilson intervals no | `closure_rework_statistics.json` now gives full-precision intervals for raw `00/01/10/11`, feasible, improving, optimum, leakage, and decode error for all 12 jobs. |
| Pooled Wilson intervals for shot proportions | Protocol §6 | Optimum, feasible and leakage present; other explicit rates incomplete | New output gives all nine intervals, retaining the original pooled values. |
| QPU minus exact IDEAL_STATEVECTOR probability with QPU repeat-mean Student-t 95% difference interval for each comparable proportion | Protocol §6; execution config `comparison_to_ideal_statevector` | Point differences present; intervals absent | New output shifts each QPU 12-repeat t interval by its fixed exact reference. Decode error has no statevector analogue. |
| QPU versus IDEAL_SHOTS difference of independent repeat means with Welch 95% interval | Protocol §6; execution config `comparison_to_shots_or_noise` | Point differences present; intervals absent | New output uses 12 QPU jobs and 12 ideal seeds without pairing. |
| QPU versus NOISE_MODEL difference of independent repeat means with Welch 95% interval | Same | Point differences present; intervals absent | New output uses 12 QPU jobs and 12 noise seeds without pairing. |
| QPU/noise repeat mean, sample SD, min/max, t interval, time order | Protocol §6 | Optimum QPU summary and some noise summaries present; incomplete across proportions | New output gives these per proportion, with QPU job times in run order. |
| Conditional objective 12-cluster bootstrap, best feasible, time-to-first-feasible | Protocol §§5–6; execution config `statistics` | Bootstrap and pooled best already present; per-job best and missing-time reason incomplete | Existing accepted bootstrap is preserved; new output gives per-job best. Time-to-first is `null` because only counts, without per-shot timestamps, were retained. |
| Comparisons disclose circuit/bit mapping/digests and resource conditions; calibration differences remain descriptive | Protocol §§6, 8 | Scattered across accepted packages | This note binds the comparison to the exact accepted digests and distinguishes readiness, historical recovery, and execution metadata below. |

The raw distribution and explicitly defined rates are in protocol §5. `P(improving)` and `P(optimum)` are the same `01` event, not independent evidence. For QPU versus ideal/noise, both decode-error repeat vectors are constant zero, so the Welch t statistic is undefined (zero standard error and undefined degrees of freedom). The new JSON records `welch_95=null` and its reason; the per-repeat and pooled Wilson intervals correctly retain a positive upper bound. This does not silently invent a zero-width Welch interval.

## Completed statistics

All 12 jobs have 256 completed shots, with pooled `(00,01,10,11,decode_error)=(264,2135,558,115,0)`. The machine-readable file contains every required interval at full precision. Selected six-decimal report values are:

| Job | 95% Wilson P(optimum) | 95% Wilson P(feasible) | 95% Wilson leakage |
|---:|---:|---:|---:|
| 1 | [0.576185, 0.693210] | [0.924709, 0.975840] | [0.024160, 0.075291] |
| 2 | [0.628302, 0.741154] | [0.934547, 0.981396] | [0.018604, 0.065453] |
| 3 | [0.652611, 0.763027] | [0.915069, 0.970086] | [0.029914, 0.084931] |
| 4 | [0.540515, 0.659607] | [0.919867, 0.972985] | [0.027015, 0.080133] |
| 5 | [0.572206, 0.689492] | [0.896238, 0.958129] | [0.041871, 0.103762] |
| 6 | [0.693525, 0.799083] | [0.896238, 0.958129] | [0.041871, 0.103762] |
| 7 | [0.697646, 0.802659] | [0.955102, 0.991629] | [0.008371, 0.044898] |
| 8 | [0.668915, 0.777511] | [0.944644, 0.986693] | [0.013307, 0.055356] |
| 9 | [0.664831, 0.773898] | [0.949819, 0.989215] | [0.010785, 0.050181] |
| 10 | [0.652611, 0.763027] | [0.924709, 0.975840] | [0.024160, 0.075291] |
| 11 | [0.596144, 0.711736] | [0.960521, 0.993907] | [0.006093, 0.039479] |
| 12 | [0.693525, 0.799083] | [0.966118, 0.996007] | [0.003993, 0.033882] |

Each job's decode-error count is zero; its Wilson 95% interval is `[0, 0.014783856425276114]`. Improving and optimum intervals are identical by the frozen event definition. The new JSON also contains the four raw-state intervals.

| P(optimum) comparison | QPU mean | Reference mean | Difference (QPU − reference) | SE | df | 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| Exact IDEAL_STATEVECTOR | 0.6949869792 | 0.6178511302 | +0.0771358490 | 0.0149091643 | 11 | [0.044321, 0.109951] |
| IDEAL_SHOTS, Welch | 0.6949869792 | 0.6337890625 | +0.0611979167 | 0.0160525614 | 14.417118 | [0.026862, 0.095534] |
| NOISE_MODEL, Welch | 0.6949869792 | 0.5250651042 | +0.1699218750 | 0.0190816909 | 20.975852 | [0.130237, 0.209607] |

The statevector value is fixed, not a 3,072-shot sample. The QPU-versus-statevector interval is the 12-job t interval shifted by that exact value. The Welch intervals treat the two sets of 12 repeats as independent. These intervals describe this frozen instance and campaign; they do not imply hardware is generally better than ideal simulation, nor quantum advantage or speedup. For the other comparable rates, including feasibility and leakage, see `closure_rework_statistics.json`.

Comparison identities: instance `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`; parameter lock `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`; canonical `b₁b₀` with q0→physical 0→c0 and q1→physical 1→c1. IDEAL_SHOTS uses the logical measured circuit, while NOISE_MODEL and REAL_QPU use target QASM `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`; their semantic relationship is validated in `../m1-transpiled-resource/TRANSPILED_RESOURCE.md`. The QPU used 12×256 shots and 24 recorded provider QPU-charge seconds; IDEAL_SHOTS and NOISE_MODEL each used 12×256 simulated shots. Static physical resources are 14 CZ, 0 SWAP and measured depth 69. The frozen noise snapshot differs from the execution-time conditions; differences are descriptive.

## Provenance requirement matrix

This matrix follows every `provenance_requirements.required_fields` entry in `real_qpu_execution_config.json`. “Original” means present in the accepted execution package at canonical HEAD. “Recovered” refers only to the separately timestamped post-execution provider retrieval in `closure_rework_provider_recovery.json`.

| Required field | Intended meaning | Original source and evidence type | Completeness |
|---|---|---|---|
| `backend_name` | Executing device | `raw/job_*.json` `backend_name`, direct execution record; manifest `backend` | Complete (`ibm_fez`) |
| `backend_version` | Device API version | `raw/job_*.json` `backend_version`, direct provider-adapter record | Complete |
| `calibration_timestamp_utc` | Calibration applicable to execution | `backend_readiness_snapshot.json` `calibration_last_update_utc` is **readiness-time**, not per-job; historical properties now recovered separately | Original per-job field absent; recovered post-execution observation |
| `circuit_digest` | Submitted physical circuit identity | `raw/submissions.json` `circuit_sha256` and manifest, execution-harness record bound to saved QASM | Complete by recorded digest; provider result object does not independently carry circuit bytes |
| `completed_shots` | Successful physical observations | `raw/job_*.json`, direct result counts and recorded total | Complete, 256 each |
| `completion_timestamp_utc` | Completion observation | `raw/job_*.json`, harness clock; provider `metrics.timestamps.finished` separately retained | Complete, meanings distinct |
| `error_info` | Failure detail or explicit no-error | No separate `error_info`; all `raw/submissions.json` entries are DONE and have no retry/error record | Equivalent no-error disposition for all successful jobs; schema field absent |
| `execution_options` | Twirling, DD, mitigation settings | `raw/submissions.json`, harness submission record; freeze | Complete |
| `job_id` | Provider identity | Raw job files, submissions, manifest and per-job payload | Complete, 12 unique IDs |
| `package_versions` | Runtime environment | `execution_environment.json`; raw provider `metrics.qiskit_version` | Complete, split across files |
| `physical_mapping` | q0/q1 and c0/c1 | `raw/submissions.json` `mapping`; freeze and QASM measurements | Complete |
| `primitive_version` | Sampler API family/version | Freeze fixes SamplerV2; `execution_environment.json` pins `qiskit_ibm_runtime=0.49.0` | Complete, split across files |
| `provider` | IBM Quantum identity | `REAL_QPU.md` and freeze; IBM job IDs and Runtime records | Complete, package-level rather than per-job field |
| `raw_counts` | Original provider register counts | All 12 `raw/job_*.json` files; newly recovered bit arrays reproduce them | Complete |
| `raw_primitive_result` | Full sampled primitive result, beyond aggregate counts | **Absent** from original job files. `closure_rework_provider_recovery.json` now contains a lossless serialization of the retrieved `PrimitiveResult` metadata and its `c` register BitArray bytes, checked against original counts | Recovered post-execution; original retention requirement not met |
| `requested_shots` | Frozen per-job budget | Submissions, job files, manifest | Complete, 256 each |
| `retry_of` | Failure/retry lineage | Submissions and job files, all explicit null | Complete; zero retries |
| `start_timestamp_utc` | Provider running start | `raw/job_*.json` `metrics.timestamps.running`, direct provider metric | Complete under nested field name |
| `status_transitions` | Submitted/running/completed history | `raw/submissions.json` has final DONE and submission time; provider metrics have created/running/finished UTC | Substantively reconstructible; no original standalone transition array |
| `submission_timestamp_utc` | Harness submission observation | Submissions, job files and manifest | Complete |

Protocol §8 additionally asks for queue, execution, wall, classical/transpilation durations and cost provenance. Original provider `metrics.timestamps` plus submission/completion times permit queue, provider-running and observed wall differences to be derived; `circuits_execution_time_ns` and per-job `usage` are retained. Separate classical and transpilation durations were not measured. Under the protocol's missing-value rule, those are `null` with `not_measured_in_original_campaign`, rather than zero. The QPU charge total is 24 seconds; the readiness-time 600-second quota is not a post-campaign account snapshot. There is no separately established paid currency charge.

## Raw result and calibration dispositions

`raw_primitive_result`: **RECOVERABLE_FROM_EXISTING_PROVIDER_RECORD**. A read-only call for each of the 12 known IBM job IDs returned a `PrimitiveResult`; all 12 recovered `c` register arrays independently decode to the original retained raw counts. Recovery timestamps, job IDs, lossless BitArray byte encodings, provider result metadata and cross-check counts are in `closure_rework_provider_recovery.json`. None of these bytes was originally retained in the accepted package; recovery does not retroactively satisfy original-at-execution retention.

Calibration: **RECOVERED_POST_EXECUTION** for a historical backend-properties timestamp, while original per-job `calibration_timestamp_utc` remains absent. The readiness snapshot recorded calibration last update `2026-10-05T19:10:26Z` at observation `21:05:00Z`. The preflight at `21:31:12Z` recorded status, compatibility and quota, but no calibration timestamp. Read-only historical `ibm_fez` properties queries at each known job's submission time returned `2026-10-05T20:42:23Z`; this was retrieved after execution. It is the provider's latest available properties update before those query times, not an originally retained per-job calibration ID or proof of the exact calibration applied during each job. Provider result execution-span times lack timezone metadata and are preserved as provider ISO strings, without silently labeling them UTC.

## Scientific impact and authority disposition

The original raw counts, job IDs, shot totals, mapping and frozen circuit binding are intact. The missing original primitive-result serialization and per-job calibration fields are **auditability deficiencies**, rather than a demonstrated corruption of the accepted hardware counts. `error_info`, `provider`, `primitive_version` and `status_transitions` are **documentation/schema mismatches** where equivalent information is retained in other named fields or files. Neither provenance deficiency supports a claim that hardware is generally superior, and neither may be silently waived.

The statistical reporting blocker is resolved by the separate offline artifacts. Main orchestration explicitly accepted the two original-retention deviations as bounded M1 auditability exceptions (`ACCEPT_WITH_DOCUMENTED_PROVENANCE_EXCEPTION`), recorded for canonical adoption in `../../decisions/DEC-0012-m1-real-qpu-provenance-disposition.md`. This does not make original retention satisfied. The separate milestone decision candidate is `../../decisions/DEC-0013-m1-milestone-closure.md`. Neither decision changes DEC-0010, DEC-0011 or their scientific payloads.

## Reproduction and boundaries

Run `python3 sources/experiments/m1-real-qpu/closure_rework_analysis.py` from repository root to reproduce the JSON on stdout, or use `--summary` for the captured human-readable stdout. It reads only canonical artifacts; it neither writes evidence nor accesses IBM. The separate provider-recovery script performs **read-only retrieval of the 12 manifest IDs** and historical properties queries for `ibm_fez`; it has no submit path. Its output documents a one-time provenance recovery and should not be mistaken for the originally retained package.

Validation captures: `closure_rework_raw_replay.stdout.txt` is a rerun of the original `analyze.py` in a disposable copy of `sources/`, so its normal output writes did not touch the accepted package; both regenerated accepted payload digests matched. `closure_rework_independent_check.stdout.txt` checks the new Wilson intervals with SciPy's binomial API and the three optimum comparison intervals with SciPy t-test APIs independently of the new analysis implementation.
