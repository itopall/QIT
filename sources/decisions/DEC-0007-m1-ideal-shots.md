# DEC-0007 — M1 IDEAL_SHOTS Acceptance

**Decision:** ACCEPT — main orchestration review, 2026-10-05. This record prepares canonical adoption of the accepted evidence; final adoption review remains with main orchestration.

## Contract and input

The accepted `IDEAL_SHOTS` package is `../experiments/m1-ideal-shots/`, run ID `m1-ideal-shots-2026-10-05-v1`. The frozen Benchmark Protocol and Config prescribe a single locked point, 12 independent simulator seeds `2026100501`–`2026100512`, and 256 completed shots per seed (3,072 total). The accepted Parameter Lock selects Grid Index 11, γ=π/2 and β=π/(4√2), with canonical lock digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. No sampling result selected or retuned these parameters.

The measured accepted logical circuit ran through `qiskit_aer.AerSimulator(method="statevector", noise_model=None)`, with one `run` call and `seed_simulator` per seed. Recorded versions: Python 3.10.12, Qiskit 2.5.2, Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3. `Result.get_counts(0)` provided raw provider counts. The circuit measures q0→c0 and q1→c1. Qiskit's `c1c0` display is the canonical `b₁b₀` order, where `01` is the unique feasible optimum. Synthetic formatter vectors and the independent Validator checked all four bitstrings and rejected the reversed mapping. All 12 runs and raw count vectors were retained; no postselection or replacement occurred.

## Result and verification

Pooled canonical `(00,01,10,11)` counts are `(292,1947,833,0)` over 3,072 observations. Pooled `P(optimum)=1947/3072=0.6337890625`, `P(feasible)=1`, and feasible conditional objective is `1.5563151041666667` cost points. The accepted locked ideal `P(optimum)=0.6178511301977578`; the finite-shot difference is `+0.0159379323`. The pooled optimum Wilson 95% interval is approximately `[0.616595,0.650648]`. Across seeds, optimum rates range from `0.58984375` to `0.66015625`, with sample SD `0.0206111271`; optimum appears in all 12 repeats.

The theoretical uniform-feasible reference has `P(optimum)=1/3`. The observed finite-shot optimum rate is `1.9013671875×` that reference. This is a distribution comparison, not a quantum-advantage claim. The complete per-seed rates, objectives, intervals, and pooled statistics are in the immutable evidence package.

Offline exact-count replay using `python3 -B sources/experiments/m1-ideal-shots/reproduce.py` matched every retained count vector and the aggregate without modifying the scientific files. Accepted canonical per-seed payload digest: `cf3e16524fba7a6efdf7cc8548a6d45466743bbe2d5473637f6e844bcd78782a`. Accepted IDEAL_SHOTS payload digest: `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`.

## Provenance timestamp resolution

The Parameter Lock JSON's `created_at_utc=2026-10-05T18:45:00Z` is fixed provenance/serialization metadata, not its physical creation time. The byte-identical accepted lock was already in Git commit `ca2af5540841b3318d0adf6734727fb37a854a66` at `16:37:13 UTC`; the local remote-tracking reflog records a push at about `16:37:31 UTC`. The IDEAL_SHOTS environment timestamp `18:20:48.758066 UTC` was recorded after the simulator calls and result writes. The generator loaded and verified the lock digest before calling `execute()`, then used `selected_parameter_point` for γ and β. The original scientific result payload already contained the lock and other upstream digests. The evidence-backed order is selection, canonical lock adoption, then IDEAL_SHOTS sampling/artifact generation. The original sampling calls lack individual timestamps; the detailed evidence and limits are retained in `../experiments/m1-ideal-shots/PROVENANCE_TIMESTAMP_REWORK.md`. No scientific count changed during the provenance review.

## Scope and downstream state

`IDEAL_SHOTS` does not constitute `NOISE_MODEL`, `REAL_QPU`, hardware-performance, speedup, or quantum-advantage evidence. It is an ideal finite-shot simulation of the accepted logical circuit. M1 remains IN_PROGRESS. `NOISE_MODEL` is independently unrun and requires its own frozen noise/device-model definition. `REAL_QPU` was not dependent on IDEAL_SHOTS acceptance; it remains blocked by live backend/execution preparation and explicit human operator authorization. No QPU execution is authorized by this decision.
