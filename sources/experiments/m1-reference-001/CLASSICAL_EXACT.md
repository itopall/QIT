# CLASSICAL_EXACT — M1 reference instance exhaustive enumeration

Record status: completed
Evidence class: `CLASSICAL_EXACT`
Run ID: `m1-reference-001-exhaustive-v1`
Recorded: 2026-10-05 (Europe/Istanbul)
Method: deterministic exhaustive enumeration of `{0,1}²`, plus direct three-choice cross-check

## Pinned inputs and artifacts

- Accepted specification: `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md`; file SHA-256 `6d90780303532e1255fb9f81060e9e88ff96b4b2e4a004241b561940ed143277`.
- Canonical instance JSON digest: `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` under `qit-m1-ascii-json-v1` (full JSON and byte rule are in the specification).
- Exact evaluator: `linear_int_v1`, `f(x_A,x_B)=4−2x_A−3x_B`, integer `cost_point`, minimize.
- Independent validation rule: `one_item_validator_v1`, binary domains and `x_A+x_B≤1`, zero tolerance; infeasible scores are diagnostic only.
- Used script: [`reproduce.py`](reproduce.py), SHA-256 `f3283b78b22f18c2a19666b09f1567e2b130340dc0d7500192bfde9c4b076a97`; executed with Python 3.10.12. The script checks the digest, exhaustive rows, and a separate `{DROP,A,B}` choice mapping.
- Captured raw output: [`enumeration.stdout.txt`](enumeration.stdout.txt), SHA-256 `274a1ef98def86e1d84b75033c95411c99aa8dd04c3eadf4ede2b351d5f21450`.

## Exhaustive result

| Canonical `b_1b_0` | `(x_A,x_B)` | Hard-feasible | Violation | Raw objective |
|---|---|---|---:|---:|
| `00` | `(0,0)` | true | 0 | 4 |
| `01` | `(0,1)` | true | 0 | 1 |
| `10` | `(1,0)` | true | 0 | 2 |
| `11` | `(1,1)` | false | 1 | −1 (diagnostic only) |

Coverage: `4/4` domain assignments, no sampling and no missing candidate. Feasible domain set `{(0,0),(0,1),(1,0)}`; feasible computational-basis set `F={00,01,10}`. **Proven minimum `1 cost_point`; complete optimum solution set `{(0,1)}` / `{01}`.** The direct choice check `{DROP:4,A:2,B:1}` agrees. Reference incumbent `(1,0)` / `10` has exact objective `2`. No stochastic uncertainty applies to this finite exhaustive proof.

## Claim boundary

This record proves only the exact reference result for this specific instance and versions. It is not an `IDEAL_STATEVECTOR`, shot, noise, transpilation or `REAL_QPU` artifact and supports no quantum advantage claim. Any future candidate must still be decoded and independently validated against the same instance digest and Validator. A rerun with changed inputs or code receives a new run ID and artifact digests; do not overwrite this record.
