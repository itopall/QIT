# DEC-0017 — M2 Stage 5 Parameter Freeze Rework

Status: COMPLETE / FROZEN
Decision date: 2026-10-06
Authority: Human Stage 5 rework instruction; canonicalization from frozen DEV evidence

## Decision and evidence

The accepted `M2_STAGE_5_REWORK_REQUIRED` review rejected the pre-freeze human proposal `(gamma=0.5, beta=0.1)`. No earlier Stage 5 policy was frozen. The independent recomputation in `../experiments/m2_stage5_freeze/maximin_dev_ranking.json` reads only the four DEV arrays in Stage 4 `statevector_parameter_landscape.json`, evaluates all 25 grid points, and orders by `min_i P_i(optimum)`. The unique winner is grid 16, `(0.7, 0.3)`, with minimum `0.005059861935360103`. Runner-up is grid 15, `(0.7, 0.1)`, at `0.004498559660205125`. The rejected `(0.5, 0.1)` is fourth at `0.0036815463171725924`.

The winner's mean DEV `P(optimum)` is `0.009015920789241603`; mean optimization enrichment is `0.4748011028529483`. Per DEV slot, in canonical slot order, `P(optimum)` is `0.007882580839583691`, `0.016372769425336286`, `0.006748470956686332`, and `0.005059861935360103`. These are `IDEAL_STATEVECTOR` results. The Stage 4 mean-selected `(0.7, 0.9)` candidate was a different selection rule and is not the frozen policy.

## Frozen execution policy

- Policy ID: `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`; `p=1`, `gamma=0.7`, `beta=0.3`; one global pair across all EVAL instances.
- Selection rule: maximize the minimum DEV `P(optimum)` across exactly the four frozen DEV instances. Prospective ties resolve by higher mean `P(optimum)`, then higher mean optimization enrichment, then ascending lexicographic `(gamma,beta)`.
- Selection used DEV only. No EVAL performance was observed. No per-instance or pressure-specific EVAL tuning and no retuning after EVAL unlock are allowed.
- Encoding: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`.
- Transpiler: `optimization_level=3`, `seed_transpiler=20261001`. Stored Stage 4 `TRANSPILED_RESOURCE` evidence shows routed CZ reductions `159→132`, `159→132`, `272→230`, `322→275`, and two-qubit depth reductions `90→65`, `90→65`, `81→71`, `107→89`, respectively. All four candidate compilations succeeded with `4N` active physical qubits and native CZ operations. The stored comparison profiles the logical QAOA circuit under a fixed earlier diagnostic parameter pair; resource reductions at the newly frozen pair remain to be measured during EVAL. A Stage 5 fixed-policy check confirms statevector equivalence of the logical and optimization-level-3 basis-compiled circuits at the frozen pair for all four DEV instances. Stage 4 did not store an explicit routed-circuit equivalence witness; target routing is supplied by Qiskit transpilation, and Stage 6 must independently decode and validate outcomes.
- Ideal shot policy: `IDEAL_SHOTS`, 1024 shots per seed, seeds `[20261001, 20261002, 20261003, 20261004, 20261005]`, 5120 total per EVAL instance. Keep separate from `IDEAL_STATEVECTOR`. Stage 4 shots were gathered at the earlier mean-selected diagnostic candidate; their probabilities are not predictions for this frozen pair. At low optimum probability, zero observed optimum counts remain possible; the old Stage 4 shot proposal's claim of <30% relative uncertainty at its minimum is unsupported by its own table.
- Classical heuristic budget remains `K_budget(N)=min(16*N^2,floor(0.25*4^N))`. DEV `k*` and wall-clock are diagnostic telemetry only.
- QOE is descriptive and records `N`, `phi_F`, `P(valid)`, `P(feasible)`, `P(optimum)`, optimization enrichment, expected feasible objective, routed CZ/two-qubit count, two-qubit depth, and later noise/hardware degradation where applicable. There is no quantum advantage or speedup threshold.

## Stage 6 contract and firewall

Each frozen EVAL instance must use the same `p=1`, `(0.7,0.3)`, encoding/mixer, classical budget, deterministic seeds and 1024 shots per seed, and transpiler policy. Independently decode and validate feasibility. No EVAL result may change any frozen policy. EVAL remains locked and unseen in Stage 5; Stage 6 was not executed. The instance manifest and Stage 4 evidence remain unchanged. REAL_QPU is prohibited pending the later explicit hardware gate. This is a robustness-oriented transferable policy for an out-of-sample experiment, not a claim of globally optimal QAOA parameters or quantum advantage.

Next gate: `STAGE_6_EVAL_UNLOCK_AND_SIMULATION_PENDING`.
