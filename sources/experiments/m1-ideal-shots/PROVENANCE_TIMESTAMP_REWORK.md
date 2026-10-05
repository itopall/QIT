# IDEAL_SHOTS provenance timestamp investigation

Status: `PROVENANCE_TIMESTAMP_CONFLICT_RESOLVED`; documentation-only candidate correction. No new sample was generated.

## Candidate preservation baseline

These are SHA-256 hashes of the files before this investigation changed `IDEAL_SHOTS.md` or added this note:

| File | Original raw SHA-256 |
|---|---|
| `environment.json` | `bb1bb0c1d729c02789f0668b5a5831439a8f4c86fa86c8ff281daee1677426e3` |
| `ideal_shots.json` | `b195a997d9d0e6583d0f3ab3cf8eb103a0bc46546cf53003df695cad01b5e9f5` |
| `IDEAL_SHOTS.md` | `4fc2d4692f226d32b6e2c03e69cfddcc1b3dbfddf7f7b9dcfe4b460a63ce5377` |
| `per_seed_results.json` | `9cd0223f7069f7e5bec6765df18faf1a3962d0beb2db07b24ff50d37e29726f4` |
| `PROPOSED_STATE_UPDATE.md` | `78ad272ffe1ba0408c610d1319f907f54453e914ecc2b4bc427b1b12336d91cd` |
| `reproduce.py` | `f52a749718d76a4203b5041d6bbd4675455846bebf48c63d43c090217a34d4d0` |
| `reproduce.stdout.txt` | `e49c9280ffdf376d565f1f4c968d179a2b7778719bb4b4623e5219b135113838` |

## Timestamp semantics and chronology

All UTC conversions below use the recorded `+03:00` local offset. Filesystem birth and modification times are supporting metadata, not immutable event logs.

| Timestamp | Source | Meaning |
|---|---|---|
| 2026-10-05 15:46:32–15:47:22 UTC | Parameter Lock `reproduce.stdout.txt` filesystem birth/mtime | Filesystem metadata for lock reproduction output. The stdout itself has no clock timestamp. |
| 2026-10-05 15:47:02 UTC | `grid_evaluation_25.json`, `parameter_lock.json`, and lock `environment.json` filesystem birth | Filesystem metadata for the local lock artifacts. The 25-point selection and lock serialization had occurred by this point if those birth times reflect original writes. |
| 2026-10-05 18:45:00 UTC | Lock JSON `created_at_utc` and lock `environment.json` `recorded_at_utc` | Fixed provenance/serialization labels, not measured scientific or file-creation times. These literal values are in the 16:37 UTC Git commit. Lock `reproduce.py` does not generate a timestamp. |
| 2026-10-05 16:37:13 UTC | Git `ca2af5540841b3318d0adf6734727fb37a854a66` author and committer dates | Git author/commit time of canonical Parameter Lock adoption. The commit includes the lock, 25-point table, report, and decision. |
| 2026-10-05 16:37:31 UTC | Local `origin/main` reflog, `update by push` to `ca2af55` | Local record of Parameter Lock push; not an independent server audit timestamp. |
| 2026-10-05 18:13:04 / 18:13:18 UTC | Git `c4f06b0` commit / local `origin/main` push reflog | Source commit and subsequent remote-tracking update before candidate generation. |
| 2026-10-05 18:20:45 UTC | Candidate `reproduce.py` mtime | Filesystem metadata for generator source before the retained result writes. |
| 2026-10-05 18:20:48.756 UTC | Candidate result JSON mtimes | Filesystem metadata for original candidate artifact writes. The exact simulator-call start/end times were not recorded. |
| 2026-10-05 18:20:48.758066 UTC | Candidate `environment.json` `generated_at_utc` | Clock reading taken after the simulator calls and result JSON writes; artifact-generation time and an upper bound on scientific execution, not execution start. |
| 2026-10-05 18:20:49 UTC | Candidate `reproduce.stdout.txt` mtime | Filesystem metadata for replay/verification output after artifact generation. Stdout has no timestamp. |
| 2026-10-05 18:21:39 UTC | Candidate report mtime | Filesystem metadata for later documentation. |

The lock's literal 18:45 value occurs *after* its byte-identical file was committed and pushed. It therefore cannot establish that scientific parameter selection followed IDEAL_SHOTS sampling. `git show ca2af55:sources/experiments/m1-parameter-lock/parameter_lock.json` and the current lock both have raw SHA-256 `e4906bd9ce59cca66dbd278c5d20ac7caff693e436a449e5bf9070a72b3660b7` and canonical digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`.

## Selection, original execution, and replay

The Parameter Lock reproduction code evaluates all 25 points with `abstract_reference.full_state`, selects the unique maximum `P(01)` using the frozen tie rule, and identifies Grid Index 11, γ=`pi/2`, β=`pi/(4*sqrt(2))`. Its stdout records 25 points, one winning candidate, table digest `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`, and lock digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. The accepted decision and full artifacts entered Git at 16:37 UTC, over 1 hour 43 minutes before candidate artifact generation. The Git commit proves that the selected input was frozen and canonical before the candidate's artifact timestamp, independent of the later-looking lock field.

For original candidate generation, `reproduce.py` calls `load_inputs()` before `execute()`. `load_inputs()` reads `sources/experiments/m1-parameter-lock/parameter_lock.json` and `sources/QIT_M1_BENCHMARK_CONFIG.json`, checks their canonical digests against pinned values, and checks the selected point. `execute()` passes `lock["selected_parameter_point"]["gamma_radians"]` and `["beta_radians"]` to `full_circuit()`. It takes the seeds and 256 shots from `config["sampling"]`, calling `AerSimulator.run()` once per seed. No numeric γ or β is passed to sampling from a second candidate list. The script's expected numeric point is an assertion, not the circuit input. The raw candidate files and their environment hash manifest were written together at 18:20:48 UTC; the generator source mtime precedes those writes. This combination supports that the digest check preceded the original 12 calls. No independent per-call signed execution log exists, so the exact call instants are not recoverable.

The original `ideal_shots.json` payload embeds the Parameter Lock, Benchmark Config, protocol, instance, accepted gate-circuit source, measured QASM3, source-commit, and per-seed payload digests. Its raw SHA-256 matches the hash written into `environment.json` at generation. Thus those references were present in the retained result payload before the later candidate report and replay stdout. The per-seed rows include seed, requested shots, measured circuit digest, raw and canonical counts. The Quantum Core spec digest is in the upstream lock, rather than separately in the IDEAL_SHOTS payload. Toolchain versions are in the generated `environment.json` and are outside the canonical scientific payload.

The post-write `reproduce.stdout.txt` reports bit-exact verification after the JSON writes. The saved stdout does not identify whether it came from the `--generate` invocation's built-in verification or a separate replay invocation. Either way, it demonstrates agreement with the saved payloads under the then-current files and versions; it does not independently date the original calls or prove their original input. Original input provenance rests on the pre-existing Git lock, generator data flow, artifact write sequence, and digest-bearing original payload.

The 12 saved count vectors, 256 shots each, 3,072 total observations, pooled `(00,01,10,11)=(292,1947,833,0)`, bit mapping, parameter point, and objective calculations were not changed. Canonical per-seed payload digest remains `cf3e16524fba7a6efdf7cc8548a6d45466743bbe2d5473637f6e844bcd78782a`; IDEAL_SHOTS payload digest remains `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`.
