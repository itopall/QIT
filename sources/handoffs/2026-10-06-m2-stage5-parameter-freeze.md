# Handoff — M2 Stage 5 Parameter Freeze Rework

Date: 2026-10-06
Status: COMPLETE / FROZEN
Next gate: `STAGE_6_EVAL_UNLOCK_AND_SIMULATION_PENDING`

Read `../decisions/DEC-0017-m2-stage5-parameter-freeze.md`, `../QIT_M2_BENCHMARK_CONFIG.json`, and `../experiments/m2_stage5_freeze/maximin_dev_ranking.json` before Stage 6. The frozen transferable policy is `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`: one `(gamma,beta)=(0.7,0.3)` pair at `p=1` for every EVAL instance. It was selected by maximin `P(optimum)` from four DEV instances only. The rejected pre-freeze `(0.5,0.1)` proposal ranked fourth. Full 25-point ranking is retained in the Stage 5 artifact.

Stage 6 must use `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`, `optimization_level=3`, `seed_transpiler=20261001`, the unchanged heuristic budget, 1024 `IDEAL_SHOTS` per seed for seeds 20261001–20261005 (5120 per instance), and independent decoding and feasibility validation. Do not retune in response to EVAL. Keep `IDEAL_SHOTS` distinct from `IDEAL_STATEVECTOR`; report all QOE dimensions without advantage or speedup thresholds. Stage 4 resources were measured at a diagnostic parameter pair, so Stage 6 must record resources for the frozen pair. Stage 5 verified logical-to-basis statevector equivalence at the frozen pair on all four DEV instances. Stage 4 did not retain an explicit routed-circuit equivalence witness.

EVAL results remain unseen; Stage 6 has not run. The manifest and Stage 4 evidence are immutable. REAL_QPU remains prohibited until its separate explicit approval gate.
