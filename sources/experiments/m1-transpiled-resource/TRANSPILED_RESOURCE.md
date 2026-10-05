# M1 TRANSPILED_RESOURCE Evidence Report

Record status: ACCEPTED evidence by main orchestration review; canonical state adoption candidate pending final review
Protocol: `m1-benchmark-protocol/1.0.0`
Selected backend target: `ibm_fez` (156 physical qubits, Heron r2 architecture)
Target snapshot canonical digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0` (`qit-m1-target-snapshot-v1`)
Transpiler config canonical digest: `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8` (`qit-m1-transpiler-config-v1`)
Transpiled resource canonical digest: `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4` (`qit-m1-transpiled-resource-v1`)
Locked parameter point: Grid Index `11` ($\gamma = \pi/2$, $\beta = \pi/(4\sqrt{2})$, digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`)

## 1. Executive Summary

Under the frozen M1 Benchmark Protocol (`QIT_M1_BENCHMARK_PROTOCOL.md`) and accepted Benchmark Parameter Lock (`DEC-0005`), this gate evaluates the target-specific physical compilation and static hardware resource requirements of the accepted M1 gate-level circuit.

The accepted logical circuit at the locked parameter point ($\gamma = \pi/2, \beta = \pi/(4\sqrt{2})$) was compiled against the physical IBM Quantum processor `ibm_fez` (Heron r2, 156 qubits, native 2Q basis `cz`) using deterministic transpilation (`seed_transpiler=20261005`, `optimization_level=1`).

Key findings:
- **Physical qubits used:** 2 (physical qubits 0 and 1, directly connected by a native CZ edge).
- **SWAP routing overhead:** Exactly 0 SWAPs (physical qubits 0 and 1 are adjacent on the heavy-hex/heron lattice).
- **Two-qubit gate count:** 14 CZ gates (1.0x ratio relative to the 14 native CX gates; zero two-qubit gate expansion).
- **Single-qubit gate count:** 77 single-qubit gates (44 `rz`, 32 `sx`, 1 `x`) decomposing the logical rotations into native basis instructions.
- **Circuit depth:** Measured depth increased from 31 (logical/native) to 69 (physical target), giving a depth overhead ratio of 2.226x.
- **Semantic equivalence:** The transpiled circuit on active physical qubits was verified against the accepted logical statevector with state distance $d_{\text{state}} = 1.30 \times 10^{-15}$ and total variation distance $\text{TV} = 6.25 \times 10^{-16}$.

This artifact constitutes target-specific compilation evidence only; no physical quantum hardware jobs were submitted, and no hardware fidelity or quantum advantage is claimed.

## 2. Toolchain Inspection and Target Backend Discovery

The local environment was inspected prior to compilation:
- **Python:** 3.10.12 (GCC 11.4.0)
- **Qiskit:** 2.5.2
- **qiskit-ibm-runtime:** 0.49.0
- **IBM Account Status:** Configured (`default-ibm-quantum-platform`), read-only discovery authorized.

### Read-Only Backend Discovery

The original read-only discovery recorded three accessible, operational physical Heron r2 processors. This table is discovery metadata, not three frozen target snapshots:

| Backend Name | Physical Qubits | Processor Family | Operational | Pending Jobs (Observed) | Calibration Timestamp (UTC) | Selection disposition |
|---|---:|---|:---:|---:|---|---|
| **`ibm_fez`** | **156** | **Heron r2** | **True** | 0 | **2026-10-05T16:10:46Z** | **SELECTED** |
| `ibm_kingston` | 156 | Heron r2 | True | 5 | 2026-10-05T15:25:52Z | Later in name order; full target metadata not retained here |
| `ibm_marrakesh` | 156 | Heron r2 | True | 6 | 2026-10-05T16:20:32Z | Later in name order; full target metadata not retained here |

### Deterministic Target Selection Rule

**Contract Finding:** `TARGET_SELECTION_RULE_NOT_FROZEN`. The frozen Benchmark Protocol (`QIT_M1_BENCHMARK_PROTOCOL.md`) and Benchmark Config (`QIT_M1_BENCHMARK_CONFIG.json`) require a target-specific physical compilation with recorded backend/topology/basis provenance, but prescribe neither a backend name nor a backend-selection rule. This accepted provenance applies the following minimal deterministic rule to the original discovery set. It does not amend the frozen protocol.

**Stable Eligibility Criteria:**
1. Accessible physical IBM Quantum processor (not a simulator).
2. Operational status confirmed at snapshot time.
3. Sufficient physical qubits for the accepted 2-qubit M1 circuit ($\ge 2$).
4. Sufficient target metadata to reconstruct the operations and coupling used by the M1 circuit, including a connected physical pair and native operations needed to transpile and measure it.
5. Compatibility with the two-qubit M1 circuit. Processor family/topology is recorded as a relevant characteristic, not used to rank otherwise eligible targets.

The frozen `ibm_fez` snapshot verifies all criteria, including 156 qubits, both directions of the (0, 1) CZ edge, and the required `cz`, `rz`, `sx`, `x`, and `measure` instructions. The captured discovery summary verifies physical status, account visibility, operation, qubit count, and Heron r2 family for `ibm_kingston` and `ibm_marrakesh`; it does not retain their full coupling/instruction metadata, so their complete eligibility cannot be independently certified from this package. Neither later-name candidate can precede eligible `ibm_fez` under the rule, whether or not its remaining metadata is sufficient.

**Deterministic Pre-Result Tie-Break:**
Among candidates satisfying the criteria, use ascending lexicographical backend-name order, without comparing calibration quality or transpilation output. The original discovery names in that order are:
`["ibm_fez", "ibm_kingston", "ibm_marrakesh"]`.
Under this rule, **`ibm_fez`** is the selected target. Its eligibility is verified from its frozen snapshot and no earlier-name candidate appears in the captured discovery set.

**Selection Boundaries:**
- **Queue independence:** Pending-job queue lengths (0, 5, and 6, respectively) were observed. The original candidate work used the lower queue as its primary rationale; that rationale is withdrawn for canonical scientific selection. Queue length does **not** enter the corrected rule or its outcome and remains observational metadata for REAL_QPU planning.
- **Pre-result criterion:** The corrected eligibility and name-order rule uses only discovery/target characteristics available before a target-specific transpilation result. The original choice of `ibm_fez` preceded its transpilation outcome, but this rule is documented during rework and applied retrospectively to the original discovery set. Its result is independent of the already observed depth, counts, and layout.
- **No backend shopping:** This package contains a single target-specific transpilation, for `ibm_fez`. The other discovered backends were not transpiled and no favorable depth or gate count was used to choose the target. They follow `ibm_fez` in the deterministic name order.

## 3. Frozen Target Snapshot

A deterministic snapshot of `ibm_fez` was captured and serialized to `target_snapshot.json` (canonical digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`):
- **Backend:** `ibm_fez` (version 2)
- **Architecture:** Heron revision 2
- **Physical qubits:** 156
- **Basis gates:** `['cz', 'id', 'rz', 'sx', 'x', 'xslow']`
- **Coupling map:** 352 directed edges (176 undirected pairs)
- **Snapshot/retrieval time:** calibration timestamp `2026-10-05T16:10:46Z`; retrieval timestamp `2026-10-05T16:45:00Z`.
- **Toolchain provenance:** Qiskit 2.5.2 and qiskit-ibm-runtime 0.49.0; the snapshot records instruction properties for target reconstruction.
- **Selected pair:** physical qubits 0 and 1, with native CZ in both directions. The snapshot contains their instruction durations/error rates and qubit properties, including CZ(0,1) duration 68 ns and error rate about 0.00630. These are calibration-sensitive observations, not a representation of future device state. The offline transpilation reconstructs its Qiskit Target solely from this frozen file; it does not query live IBM services.

## 4. Transpiler Configuration

The actual invocation is recorded in `transpiler_config.json` (canonical digest: `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`):
- **Entry point:** `qiskit.compiler.transpile`
- **Explicit positional input:** the accepted measured logical circuit at the locked parameter point.
- **Explicit keyword arguments:** `target` (reconstructed from the frozen snapshot), `optimization_level=1`, and `seed_transpiler=20261005`.
- **Omitted keywords:** `initial_layout`, `layout_method`, `routing_method`, and `translation_method`. Their JSON `null` values mean *not supplied*; their Qiskit 2.5.2 API defaults are `None`. The record does not assert which internal layout/routing/translation passes Qiskit automatically selected.
- **Observed result:** Qiskit selected $\{q_0 \mapsto 0, q_1 \mapsto 1\}$; this mapping is an output, not an explicit layout input.
- **Pinned toolchain:** Qiskit 2.5.2. Its default behavior is material to exact circuit reproduction.

**Provenance correction:** The earlier candidate JSON falsely named `sabre` / `sabre` / `translator` as configured methods. Explicitly supplying those names selects another physical pair in this environment; it was not the invocation that generated the saved QASM. The corrected JSON records omitted method keywords. Its digest changed from `3c0020772de5930a7c0ae8cdf9d8c099d2d9213e1b4753d8768bfd383a3e39b7` to `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`. Because `transpiled_resource.json` references that digest, its canonical digest changed from `365b039a25c40831f63ca733aa4e4db85ce5d729992207997f8c1ac651bd2b49` to `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. The saved physical QASM, resource values, target snapshot, and accepted Parameter Lock did not change.

## 5. Logical vs. Physical Resource Comparison

| Metric | Logical / Native Circuit | Physical Transpiled Circuit (`ibm_fez`) | Resource Delta | Overhead Ratio |
|---|---:|---:|---:|---:|
| Logical Data Qubits | 2 | 2 | 0 | 1.000x |
| Physical Qubits Used | N/A | 2 (qubits 0, 1) | — | — |
| Unmeasured Depth | 30 | 68 | +38 | 2.267x |
| Measured Depth | 31 | 69 | +38 | 2.226x |
| Two-Qubit Gates | 14 (`cx`) | 14 (`cz`) | 0 | 1.000x |
| Single-Qubit Gates | 20 | 77 (44 `rz`, 32 `sx`, 1 `x`) | +57 | 3.850x |
| Measurements | 2 | 2 | 0 | 1.000x |
| Total Quantum Gates | 34 | 91 | +57 | 2.676x |
| Total Operations | 36 | 93 | +57 | 2.583x |
| Explicit SWAPs | 0 | 0 | 0 | 1.000x |
| Ancilla Qubits | 0 | 0 | 0 | — |

## 6. Structural and Semantic Verification

1. **Target validity:** All instructions in the physical circuit (`cz`, `sx`, `x`, `rz`, `measure`) belong to `ibm_fez`'s target operations.
2. **Layout and bit mapping:**
   - Virtual $q_0 \leftrightarrow x_B \mapsto \text{physical qubit } 0 \to \text{clbit } 0$.
   - Virtual $q_1 \leftrightarrow x_A \mapsto \text{physical qubit } 1 \to \text{clbit } 1$.
   - The measurement register readout in canonical Qiskit format `c1c0` matches the canonical written state $b_1b_0$.
3. **Parameter preservation:** The locked angles $\gamma = \pi/2$ and $\beta = \pi/(4\sqrt{2})$ are preserved exactly in the single-qubit phase and mixer rotation arguments.
4. **Semantic equivalence (exact cross-check):**
   - State distance: $d_{\text{state}} = 1.30 \times 10^{-15} < 10^{-12}$ (PASS)
   - Total variation distance: $\text{TV} = 6.25 \times 10^{-16} < 10^{-12}$ (PASS)
   - Output distribution at active physical qubits $(0, 1)$ matches abstract ideal probabilities:
     - $P(00) \approx 0.097631$
     - $P(01) \approx 0.617851$ ($P_{\text{optimum}}$)
     - $P(10) \approx 0.284518$
     - $P(11) \approx 0.0$ ($P_{\text{leakage}} < 10^{-30}$)
5. **Determinism:** Offline rerun against the frozen target snapshot produces the saved OpenQASM 2.0 text exactly, the same mapping and resource values, and verifies the corrected resource digest (`2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`).

## 7. Artifact Manifest

The accepted evidence package is organized in `sources/experiments/m1-transpiled-resource/`:
1. `target_snapshot.json` — Immutable captured target metadata for `ibm_fez` (no credentials).
2. `transpiler_config.json` — Immutable compiler settings and parameter binding.
3. `transpiled_resource.json` — Complete machine-readable resource report and delta analysis.
4. `transpiled_circuit.qasm` — Standalone OpenQASM 2.0 representation of physical circuit.
5. `environment.json` — Execution environment, dependencies, and pinned input SHA-256 hashes.
6. `reproduce.py` — Standalone offline reproduction and self-check script.
7. `reproduce.stdout.txt` — Captured stdout from verification run.
8. `TRANSPILED_RESOURCE.md` — This comprehensive human-readable report.

## 8. Scientific Interpretation and Limitations

- **What this evidence establishes:** The accepted M1 gate-level QAOA circuit can be mapped onto physical IBM Heron r2 hardware (`ibm_fez`) using directly adjacent physical qubits with 0 SWAPs and exactly 14 native CZ gates, requiring a measured circuit depth of 69.
- **What this evidence does NOT establish:**
  - This is NOT physical execution evidence (`REAL_QPU`).
  - This is NOT noise simulation evidence (`NOISE_MODEL`).
  - This does NOT guarantee high fidelity or positive quantum signal on hardware.
  - This does NOT constitute quantum advantage or runtime speedup.
