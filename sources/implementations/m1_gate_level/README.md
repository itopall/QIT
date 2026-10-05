# QIT M1 gate-level implementation and validation

**Result: ACCEPT for ideal, noiseless gate-level implementation/validation.** This package realizes the accepted two-qubit Quantum Core specification without changing `/home/vest/QIT/sources`. It contains no IBM Runtime connection, QPU job, noise benchmark or quantum advantage claim.

## Reproduce

From the task workspace directory, with the existing Python environment:

```text
python3 -m unittest discover -s outputs/qit_m1_gate_level -p 'test_*.py' -v
python3 outputs/qit_m1_gate_level/run_validation.py
```

The first command ran **9 tests: 9 PASS, 0 FAIL**. The second ran **675 recorded checks: 675 PASS, 0 FAIL**, covering the specified β/γ grids, 20 deterministic extra pairs, boundary/periodicity checks, relative-phase inputs, `|11⟩` outside behavior and all five negative fixtures. The actual test log is [`reports/unittest.txt`](reports/unittest.txt); per-case metrics and thresholds are in [`reports/validation_report.json`](reports/validation_report.json).

## Implementation and evidence

- [`gate_circuits.py`](gate_circuits.py): deterministic preparation; primitive `ry`, `x`, `cx`, `p`, `h`, `rz` gate-level phase/mixer; full `p=1` circuit and `q_j→c_j` measurement mapping. No `UnitaryGate`, `initialize`, postselection or target-matrix injection.
- [`abstract_reference.py`](abstract_reference.py): independent SciPy matrix-exponential reference and separate accepted closed-form self-check. It imports no gate synthesis code.
- [`candidate_validation.py`](candidate_validation.py): independent decode/feasibility/objective decision. `11` remains hard-infeasible despite diagnostic objective `−1`.
- [`validation_metrics.py`](validation_metrics.py), [`test_gate_level.py`](test_gate_level.py), [`run_validation.py`](run_validation.py): global-phase-aware metrics, automated tests and full validation run.
- [`reports/abstract_statevectors.json`](reports/abstract_statevectors.json) and [`reports/gate_statevectors.json`](reports/gate_statevectors.json): separate `IDEAL_STATEVECTOR` artifacts for all 45 parameter pairs, each with canonical amplitudes/probabilities and provenance.
- [`reports/resource_report.json`](reports/resource_report.json) and [`reports/environment.json`](reports/environment.json): measured untranspiled circuit resources, package versions and source/canonical hashes.

The accepted spec SHA-256 is `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`; instance digest is `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`.

## Measured maxima

| Metric | Maximum | Limit |
|---|---:|---:|
| Preparation state distance | `2.484×10⁻¹⁶` | `10⁻⁷` |
| Mixer operator distance upper bound | `1.306×10⁻¹⁵` | `10⁻⁷` |
| Phase operator distance upper bound | `1.041×10⁻¹⁵` | `10⁻⁷` |
| Leakage probability | `1.261×10⁻³²` | `10⁻⁸` |
| Full state distance | `1.279×10⁻¹⁵` | `10⁻⁶` |
| Full distribution total variation | `9.957×10⁻¹⁶` | `10⁻⁶` |
| Independent reference self-check | `1.262×10⁻¹⁵` | `10⁻¹²` |

Operator distances are spectral-norm **upper bounds** after fitting one global phase to the entire four-dimensional operator, so passing the bound proves the specified minimum-phase `d_op` passes. State distances use a numerically stable aligned-vector norm.

## Measured untranspiled resources

All counts are for the unchanged canonical gate-level circuits at `γ=π/4`, `β=π/(2√2)`; the circuit shapes/counts are parameter invariant. No target backend was selected or transpiled.

| Segment | Gate counts | Two-qubit gates | Unitary depth | Total depth |
|---|---|---:|---:|---:|
| Preparation | `ry:3, x:2, cx:2` | 2 | 6 | 6 |
| Phase | `p:5, cx:2` | 2 | 6 | 6 |
| Mixer | `cx:10, ry:4, x:2, h:2, rz:2` | 10 | 18 | 18 |
| Full, with measurement | `cx:14, ry:7, p:5, x:4, h:2, rz:2, measure:2` | 14 | 30 | 31 |

Logical data qubits: **2**; ancilla: **0**; postselection: **none**. Physical qubits, routing, queue/QPU time, money cost, shots and target-transpiled resources are `null` with reasons in the resource report. The full Benchmark protocol remains open, and M1 remains incomplete.
