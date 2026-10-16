# Milestone M3 — Track 4 Comparison Protocol Administrative Erratum (v1)
## Randomized Search Seed Derivation & Execution Plan Specification (D-WP6-01)

**Document Type:** Formal Protocol Erratum & Traceable Administrative Addendum  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4B / BENCHMARK_RUNNER_FREEZE` Follow-Up Closure  
**Task ID:** `QIT-M3-G4B-WP6-DOC-CLOSURE-01`  
**Decision Reference:** `D-WP6-01` (Randomized Search Seed Contract)  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md), [`docs/m3/M3_ACCEPTANCE_AND_GATES.md`](M3_ACCEPTANCE_AND_GATES.md), [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md), [`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md`](G_M3_4B_WP6_FREEZE_RECORD.md)  
**Reference Protocol:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)  
**Approved Frozen Protocol SHA-256:** `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`  
**Canonical Implementation:** [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) (`33a640cd78bd2dfbf2acd9702e42b97a1f0d994de6b13cfa2a30a46510e67ad2`)  
**Canonical Test Suite:** [`experiments/m3/test_benchmark_runner.py`](../../experiments/m3/test_benchmark_runner.py) (`5e470dd38e8f4f535cb8ebcb4463419d5f0c341980c70dacc33442e03ed97db5`)  
**Status:** `FROZEN_PROTOCOL_ADMINISTRATIVE_ERRATUM`  
**Execution Authorization:** Benchmark execution (WP7) remains strictly **`NOT_AUTHORIZED`**.

---

## 1. Context and Purpose

The Track 4 Competitive Classical Comparison Protocol ([`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)) was cryptographically frozen under Gate `G-M3-4A` at SHA-256 digest `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` ([`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md)).

In the frozen protocol:
- Section 2.1 (Table: Benchmark Algorithm Portfolio) and Section 2.2 specify that the stochastic classical heuristic, **Randomized Search**, is evaluated under $K=4096$ draws across $R=10$ independent repetitions with locked PRNG seeds.
- However, while the draw budget ($K=4096$) and repetition count ($R=10$) were frozen, the exact mathematical derivation formula for the PRNG seeds across the 32 canonical fixtures was left to the runner implementation specification.

During the execution of Work Package 6 (WP6: Benchmark Runner & Manifest Engine Foundation), canonical project decision **`D-WP6-01`** formally fixed and approved the exact deterministic seed formula. Gate `G-M3-4B` ([`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md`](G_M3_4B_WP6_FREEZE_RECORD.md)) froze the implementation implementing this formula, noting that an administrative erratum should be recorded to formally close the documentation synchronization item.

### Absolute Protocol Immutability Guarantee
This erratum is an independent, companion administrative document. It does **NOT** alter, modify, re-encode, or overwrite [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md). The original protocol's cryptographic digest (`a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`) remains strictly intact and unchanged.

---

## 2. Randomized Search Seed Contract (D-WP6-01)

Under decision `D-WP6-01`, PRNG seeds for the stochastic Randomized Search algorithm are deterministically computed via the affine formula:

$$\text{Seed}(\text{slot}, \text{repeat}) = 20271101 + 10000 \times \text{slot} + \text{repeat}$$

### 2.1 Parameter Semantics and Valid Ranges
All parameters are verified and enforced in [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) (`compute_rs_seed`) and validated in [`experiments/m3/test_benchmark_runner.py`](../../experiments/m3/test_benchmark_runner.py) (`test_05`, `test_07`):

1. **Epoch Base (`RS_SEED_BASE = 20271101`):**  
   Deterministic integer constant designating the M3 benchmark planning epoch.
2. **Slot Multiplier (`RS_SEED_SLOT_MULTIPLIER = 10000`):**  
   Stride factor guaranteeing complete non-overlapping partition blocks across fixtures.
3. **Fixture Slot ($\text{slot} \in [1, 32]$):**  
   Derived directly from the 1-indexed fixture identifier across the 32 canonical Task 31B fixtures (`fixture_01` through `fixture_32`):
   - Group A (Sparse Unique Witness, $N_{\text{feas}}=1$): $\text{slot} \in [1, 16]$.
   - Group B (Moderate Feasible, $6 \le N_{\text{feas}} \le 20$): $\text{slot} \in [17, 32]$.
   - Type rule: Strictly a positive primitive Python `int`. Booleans (`True`/`False`), floating point values, strings, or out-of-range integers ($< 1$ or $> 32$) fail closed with `TypeError` or `ValueError`.
4. **Repetition Index ($\text{repeat} \in [0, 9]$):**  
   0-indexed integer corresponding to the $R=10$ independent stochastic repetitions.
   - Type rule: Strictly a non-negative primitive Python `int`. Booleans, floats, or values outside $[0, 9]$ fail closed.

### 2.2 320 Unique Seed Requirement
Because the repetition range $[0, 9]$ is strictly less than the multiplier ($10000$), distinct slot and repetition combinations are mathematically guaranteed to never collide:

$$\forall (\text{slot}_1, \text{repeat}_1) \ne (\text{slot}_2, \text{repeat}_2) \implies \text{Seed}(\text{slot}_1, \text{repeat}_1) \ne \text{Seed}(\text{slot}_2, \text{repeat}_2)$$

- **Total Seed Count:** Exactly $32 \times 10 = 320$ unique PRNG seeds.
- **Slot Boundaries:**
  - `fixture_01` (Slot 1): `20281101` (repeat 0) to `20281110` (repeat 9).
  - `fixture_16` (Slot 16, Group A terminus): `20431101` (repeat 0) to `20431110` (repeat 9).
  - `fixture_17` (Slot 17, Group B origin): `20441101` (repeat 0) to `20441110` (repeat 9).
  - `fixture_32` (Slot 32, Group B terminus): `20591101` (repeat 0) to `20591110` (repeat 9).

### 2.3 Deterministic Algorithms Seed Policy
For all deterministic algorithms in the portfolio (CP-SAT, DFS, Greedy), the seed attribute in every execution descriptor is strictly required to be `None`. Any non-`None` seed assignment to a deterministic algorithm is rejected as a schema and integrity error (`ManifestSchemaError`).

---

## 3. Benchmark Campaign Case Inventory (896 Planned Cases)

The benchmark runner manifest compiler deterministically generates exactly 896 case descriptors partitioned strictly into PRIMARY and DIAGNOSTIC subsets, satisfying Section 7.3 of the Track 4 protocol:

```
Total Planned Cases: 896
├── PRIMARY Execution Cases (416)
│   ├── Deterministic Solvers (CP-SAT, DFS, Greedy): 32 fixtures × 3 solvers × 1 repeat (R=1) = 96 cases (seed=None)
│   └── Stochastic Solver (Randomized Search): 32 fixtures × 1 solver × 10 repeats (R=10) = 320 cases (320 unique seeds)
└── DIAGNOSTIC Timing Jitter Cases (480)
    ├── CP-SAT Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases (seed=None)
    ├── DFS Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases (seed=None)
    ├── Greedy Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases (seed=None)
    └── Randomized Search Diagnostic: 0 cases (R_diag=0, strictly segregated)
```

### 3.1 PRIMARY Benchmark Cases ($N_{\text{primary}} = 416$)
Primary cases evaluate canonical solve quality, status, and official runtimes:
- **CP-SAT, DFS, Greedy:** Evaluated once per fixture ($R=1$). Total = $32 \times 3 \times 1 = 96$ cases.
- **Randomized Search:** Evaluated across 10 repetitions per fixture ($R=10$). Total = $32 \times 1 \times 10 = 320$ cases.

### 3.2 DIAGNOSTIC Benchmark Cases ($N_{\text{diag}} = 480$)
Diagnostic cases quantify OS/governor/cache volatility and system jitter ($s_{\text{jitter}}$, $\text{CV}_{\text{jitter}}$):
- **CP-SAT, DFS, Greedy:** Evaluated over 5 repetitions per fixture ($R_{\text{diag}}=5$). Total = $32 \times 3 \times 5 = 480$ cases.
- **Randomized Search:** Has zero diagnostic cases ($R_{\text{diag}}=0$). Stochastic volatility is captured directly through its 10 primary repeats.

### 3.3 Strict Segregation Rule
Diagnostic repetition measurements must remain strictly segregated from primary benchmark scores. In accordance with Section 7.3 of [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md), diagnostic runtimes must never be pooled, averaged into, or conflated with the official primary solve times or success rates.

---

## 4. Canonical Traceability and Verification Sources

The properties articulated in this erratum are authoritatively implemented and verified in the frozen codebase:

| Verification Target | File Path | Authoritative Source Lines | Test Suite Verification |
| :--- | :--- | :--- | :--- |
| **Seed Constants & Formula** | [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | L56–L57, L90–L108 | `test_05`, `test_07`, `test_33` |
| **320 Unique RS Seeds** | [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | L428–L448 | `test_06`, `test_33` |
| **Deterministic Seed=None** | [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | L228–L231, L449–L467 | `test_06` |
| **896 Case Inventory (416/480)** | [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | L59–L61, L490–L505 | `test_03`, `test_04`, `test_32` |
| **Canonical Sorting Order** | [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | L507–L514, L591–L596 | `test_08`, `test_14` |
| **WP6 Freeze Record** | [`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md`](G_M3_4B_WP6_FREEZE_RECORD.md) | Section 5 (L95–L119) | Gate Freeze Evidence |

---

## 5. Administrative Closure Statement

With the publication of this document (`docs/m3/TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md`), the open documentation follow-up item concerning the D-WP6-01 Randomized Search seed formula recorded under Gate `G-M3-4B` and in `sources/PROJECT_STATE.md` is formally closed.

The status of the Track 4 protocol remains `PROTOCOL_FROZEN`. Transition to Work Package 7 (WP7) or real benchmark execution remains strictly `NOT_AUTHORIZED`.
