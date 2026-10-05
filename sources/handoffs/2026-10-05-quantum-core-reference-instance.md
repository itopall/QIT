# Handoff — Quantum Core resumes with accepted M1 instance

Date: 2026-10-05
From: Benchmark / main orchestration acceptance
To: Quantum Core
Status: input blockage resolved; specification gate READY/ACTIVE

## Fixed inputs

Read `../QIT_M1_REFERENCE_INSTANCE_SPEC.md`, `../decisions/DEC-0002-m1-reference-instance.md`, and `../experiments/m1-reference-001/CLASSICAL_EXACT.md` before defining the operator. The accepted spec file SHA-256 is `6d90780303532e1255fb9f81060e9e88ff96b4b2e4a004241b561940ed143277`.

| Contract | Fixed value |
|---|---|
| `problem_id` / `instance_id` | `one-item-two-options-or-drop` / `m1-reference-001` |
| `instance_digest` | `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` |
| Exact evaluator / Validator | `linear_int_v1` / `one_item_validator_v1`; minimize `f=4−2x_A−3x_B`, hard `x_A+x_B≤1` |
| Encoding | `m1-two-bit-direct/1.0.0`; `b_1=x_A`, `b_0=x_B`; canonical `|b_1b_0⟩`, `q_1q_0` |
| Feasible basis | `F={00,01,10}`; `11` structurally decodes to `(1,1)` then fails hard validation |
| Objective table | `00→4` (DROP), `01→1` (B, proven optimum), `10→2` (A, incumbent); `11→−1` diagnostic only, infeasible |
| Reference incumbent | `(x_A,x_B)=(1,0)`, `10`, exact objective `2` |

## Still owned by Quantum Core

Select and justify the **quantum** initial state (the incumbent is a feasible seed, not an automatically chosen preparation), state-preparation conditions/cost, Hermitian `H_M` including `11` outside block, transition weights, preservation and separate connectivity/reachability evidence, `U_M(β)`, phase scaling and `11` energy extension, and abstract-versus-gate-level equivalence/resource acceptance conditions. Do not infer the mixer from the instance table. Do not implement a circuit or treat the `CLASSICAL_EXACT` record as quantum evidence.

Benchmark's full protocol gate remains open; IBM QPU remains blocked by a gate-level circuit and frozen Benchmark protocol. M1 remains IN_PROGRESS.
