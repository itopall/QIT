# M1 gate-level validation — immutable IDEAL_STATEVECTOR evidence

Record ID: `m1-gate-level-ideal-2026-10-05-v1`  
Date: 2026-10-05  
Gate decision: ACCEPTED by main orchestration review  
Evidence class: `IDEAL_STATEVECTOR` (ideal noiseless gate-level implementation/validation)

## Frozen inputs and scope

- Instance: `m1-reference-001`; instance digest: `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`.
- Accepted Quantum Core specification: `../../QIT_QUANTUM_CORE_M1_SPEC.md`, SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`.
- Canonical basis: `|00⟩,|01⟩,|10⟩,|11⟩`; feasible set `F={00,01,10}`; `11` hard-infeasible. Two logical data qubits, no ancilla or postselection.
- Gate-level source and separate abstract reference: `../../implementations/m1_gate_level/`. The accepted run's original commands and environment are preserved byte-for-byte in its `README.md` and `reports/environment.json`. Those commands refer to the original `outputs/qit_m1_gate_level/` location; to reproduce after canonical installation, first copy this implementation directory to a writable scratch location and invoke the same test runner and `run_validation.py` there. The runner writes reports beside itself; do not overwrite this evidence snapshot.
- The report's recorded canonical `PROJECT_STATE.md` and workstream `STATE.md` hashes are pre-closure input hashes; closure changes those state files without changing the accepted mathematical specification or implementation.

## Result

Automated unit tests: **9 PASS / 9 total**, 0 FAIL (`reports/unittest.txt`). Full validation: **675 PASS / 675 checks**, 0 FAIL (`reports/validation_report.json`), across 45 full `p=1` parameter pairs, the specified grids and 20 deterministic extra pairs. Boundary/periodicity, relative-phase inputs, the `|11⟩` outside block, independent Validator and five negative fixtures were checked. The full per-check counts, parameter cases and fixture outcomes remain in the unchanged validation report.

| Measured maximum | Value | Accepted limit |
|---|---:|---:|
| Preparation `d_prep` | `2.4837743550033347e-16` | `1e-7` |
| Mixer operator `d_op` upper bound | `1.3059877103486639e-15` | `1e-7` |
| Phase operator `d_op` upper bound | `1.0408340855860843e-15` | `1e-7` |
| Leakage probability | `1.2613432696075574e-32` | `1e-8` |
| Full-state `d_state` | `1.2787388768902988e-15` | `1e-6` |
| Full-distribution TV | `9.957312752106873e-16` | `1e-6` |
| Abstract-reference self-check | `1.2620104872427926e-15` | `1e-12` |

Operator values are spectral-norm upper bounds after one global phase is fitted to the full four-dimensional operator. The independent abstract reference imports no gate decomposition. The statevector artifacts record canonical amplitudes and probabilities for every full parameter pair.

## Logical/native untranspiled resources

Sample parameters: `γ=π/4`, `β=π/(2√2)`; gate counts are invariant across tested parameter values. Depths use Qiskit `circuit.depth()`. Each segment uses two logical data qubits, zero ancilla and no postselection.

| Segment | Native gate counts | Two-qubit gates | Unitary depth | Total depth |
|---|---|---:|---:|---:|
| Preparation | `ry:3, x:2, cx:2` | 2 | 6 | 6 |
| Phase | `p:5, cx:2` | 2 | 6 | 6 |
| Mixer | `cx:10, ry:4, x:2, h:2, rz:2` | 10 | 18 | 18 |
| Full `p=1` with measurement | `cx:14, ry:7, p:5, x:4, h:2, rz:2, measure:2` | 14 | 30 | 31 |

No target backend was selected. Physical qubits, routing, target-transpiled resources, duration, QPU and queue time are `null` in `reports/resource_report.json` with reasons. This record makes no `IDEAL_SHOTS`, `NOISE_MODEL`, `TRANSPILED_RESOURCE` or `REAL_QPU` claim. It does not close M1 or the Benchmark protocol.

## Immutable artifact inventory

The following SHA-256 digests identify the exact archived files under `../../implementations/m1_gate_level/`. Preserve these bytes for this evidence version; publish a new record/run ID for any rerun or correction.

| Relative artifact | SHA-256 |
|---|---|
| `README.md` | `9d0a7483c5f9cbcf683f7f955f53d86974d81fe82beeddfc03f00caeffb5b167` |
| `abstract_reference.py` | `060f66c37642eabff5a7841538289b11db1f0f10dab30c162259c26274f3e281` |
| `candidate_validation.py` | `c71a53353359c5eb1ab358aa66e29473f1467f3baf9affe1ece3b9c25b745354` |
| `gate_circuits.py` | `139e79d04a8bb05083c0cec86852252198935beee0f372c8dd5bce3539161514` |
| `run_validation.py` | `98ae4d536e06a3226f59a07b4f8e9a3dd4ae72ca4d626d3b5c0c3ce22f90cdbb` |
| `test_gate_level.py` | `39d9d041ce2c23dd7d5f1a6143ff97eccfd165f74a246e8481f8b69f14ffc22b` |
| `validation_metrics.py` | `adb549e848a3bb17683122763d8de21776050729dc55c8a67f79bc26da55b456` |
| `reports/abstract_statevectors.json` | `49bbf286c3311e2e53106a53c91f15d659ea64a61360ccef9208bf884f62f191` |
| `reports/gate_statevectors.json` | `62e39eb54892611478410aa4388632d6cdfa0a188488f2d0a089c3070c7dbbcb` |
| `reports/validation_report.json` | `9c8ce2970070ac7cb0e72c68ad47da55c71f37bc9dbb5b9a36cdd303232c942f` |
| `reports/resource_report.json` | `d2b4ea097159aa35a3125614327c7c9779ef5b5acaf0366dcfee1fc0a524e2c7` |
| `reports/environment.json` | `5dea8fb082baef692f35525372b129cbf137e16d8e89feb94d6886e9545ca483` |
| `reports/unittest.txt` | `e961ff060ca99c347c1857da995bb1d23c55d345bd583ac507665a57debbf17e` |

Environment: Python 3.10.12; Qiskit 2.5.2; Qiskit Aer 0.17.2; NumPy 2.2.6; SciPy 1.15.3. The full platform, commands, source and canonical-input digests are recorded in the archived environment report.
