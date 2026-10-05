# DEC-0002 — Accept the M1 reference instance

Status: ACCEPTED
Decision date: 2026-10-05 (Europe/Istanbul)
Authority: main orchestration review
Scope: M1 reference problem package only

## Decision

Accept `../QIT_M1_REFERENCE_INSTANCE_SPEC.md` byte-for-byte as the M1 reference instance package (file SHA-256 `6d90780303532e1255fb9f81060e9e88ff96b4b2e4a004241b561940ed143277`). Its original recommendation text is preserved as part of the reviewed artifact; this record carries the subsequent acceptance. The instance's canonical JSON has `instance_digest=sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` under `qit-m1-ascii-json-v1`.

The chosen family is `one-item-two-options-or-drop`, instance `m1-reference-001`: `x_A,x_B∈{0,1}`, minimize `4−2x_A−3x_B cost_point`, hard constraint `x_A+x_B≤1`. Independent `one_item_validator_v1` applies the constraint after structural decode. Encoding `m1-two-bit-direct/1.0.0` uses canonical `|b_1b_0⟩`, `q_1↔x_A`, `q_0↔x_B`, `F={00,01,10}`; `11` decodes structurally but is hard-infeasible. Exhaustive `CLASSICAL_EXACT` evidence proves the unique optimum `01` with objective `1`; the reference incumbent is `10` with objective `2`.

## Rationale and limits

Two logical qubits and four domain candidates provide a small end-to-end M1 fixture with a genuine infeasible state. The exact result is reproducible without relying on inherited BNAO semantics or any quantum result. The instance's raw objective at infeasible `11` is `−1`, which tests that no quantum candidate bypasses independent feasibility validation.

This decision resolves Quantum Core's missing instance/Validator/Encoding/F input blockage. It does **not** select a quantum initial state, mixer Hamiltonian, phase extension or gate-level circuit. It does not accept the full Benchmark protocol, remove the IBM QPU block, or complete M1. Quantum Core remains ACTIVE with its specification gate READY; Benchmark remains READY_PARALLEL with its full protocol gate open.

## Trace and change control

Exact evidence: `../experiments/m1-reference-001/CLASSICAL_EXACT.md`, with the used reproduction script and captured enumeration output. Any change to variables, costs, constraint, bit order, Validator, encoding or canonicalization requires new versions/digests, a superseding decision and Quantum Core/Benchmark impact review. The accepted spec and exact record are immutable evidence of this decision.
