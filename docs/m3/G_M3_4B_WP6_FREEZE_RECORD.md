# Milestone M3 — Gate G-M3-4B Freeze Record
## Track 4 Benchmark Runner & Manifest Engine Cryptographic Freeze (WP6)

**Document Type:** Formal Gate Freeze Record  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4B / BENCHMARK_RUNNER_FREEZE`  
**Work Package:** `WP6 — Benchmark Runner & Manifest Engine Foundation`  
**Contract:** `QIT-M3-WP6-CONTRACT-01 v1.0`  
**Decision:** `COMPONENT_FROZEN`  
**Authorization:** `HUMAN_APPROVED_FOR_WP6_FREEZE_EXECUTION`  
**Task ID:** `QIT-M3-G4B-WP6-FREEZE-EXECUTION-01`  
**Authority Statement:** Human operator has explicitly authorized and confirmed the cryptographic freeze of the WP6 mock-only Benchmark Runner and Manifest Engine under Gate G-M3-4B.  
**Git Branch:** `main`  
**Git Initial HEAD:** `a21f9c256a551dad2e891a82e019b650b317585f`  
**Freeze Timestamp (UTC):** `2026-10-16T14:07:00Z`  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md), [`docs/m3/M3_ACCEPTANCE_AND_GATES.md`](M3_ACCEPTANCE_AND_GATES.md), [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md), [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md)  

---

## 1. Scope of Human Approval & Work Package Identity

The human operator explicitly authorized the cryptographic freeze of Work Package 6 (WP6) under Gate `G-M3-4B` via authorization token `HUMAN_APPROVED_FOR_WP6_FREEZE_EXECUTION` for task packet `QIT-M3-G4B-WP6-FREEZE-EXECUTION-01`.

This authorization:
1. Formally freezes the accepted mock-only Benchmark Runner and Manifest Engine implementation adhering strictly to Binding Contract `QIT-M3-WP6-CONTRACT-01 v1.0`.
2. Confirms that WP6 is strictly a deterministic manifest planning, serialization, and verification component (`mock-only` / `zero-execution`).
3. Establishes the canonical cryptographic baselines for `experiments/m3/benchmark_runner.py` and `experiments/m3/test_benchmark_runner.py`.
4. Applies strictly and exclusively to the approved file versions and SHA-256 digests. It does **NOT** authorize execution of real solvers, real oracles, Aer simulations, QPU calls, benchmark runs, or the opening of WP7.

---

## 2. Frozen Resources & Cryptographic Digest Verification

The frozen WP6 files and their authoritative SHA-256 digests were independently verified:

| File Path | Description | Computed SHA-256 Digest | Status |
| :--- | :--- | :--- | :---: |
| [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) | Canonical WP6 Benchmark Runner & Manifest Engine | `33a640cd78bd2dfbf2acd9702e42b97a1f0d994de6b13cfa2a30a46510e67ad2` | **MATCH** |
| [`experiments/m3/test_benchmark_runner.py`](../../experiments/m3/test_benchmark_runner.py) | WP6 Synthetic Test Suite (33/33 Tests) | `5e470dd38e8f4f535cb8ebcb4463419d5f0c341980c70dacc33442e03ed97db5` | **MATCH** |

### Environment & Governance Parameters
- **Schema Version:** `1.0.0`
- **Bound Git HEAD:** `a21f9c256a551dad2e891a82e019b650b317585f`
- **Track 4 Comparison Protocol SHA-256:** `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`
- **Canonical Timeout:** `30` seconds (integer)
- **Randomized Search Seed Base:** `20271101`
- **Randomized Search Slot Multiplier:** `10000`

---

## 3. Binding Acceptance Conditions (BC-01 through BC-05)

The implementation satisfies all five binding conditions under `QIT-M3-WP6-CONTRACT-01 v1.0` as verified in source code and synthetic test coverage:

- **BC-01 (Zero Execution Policy):**  
  `BenchmarkRunner` strictly exposes two public methods: `build_manifest() -> RunManifest` and `verify_manifest(manifest: RunManifest) -> bool`. No execution interfaces (`execute()`, `solve()`, `run_campaign()`, `simulate_mock_plan()`) or arbitrary `Callable` injections exist. Solvers and oracles are never invoked or executed.
- **BC-02 (Canonical Hash Scope & Envelope Partitioning):**  
  `manifest_content_digest` covers strictly deterministic canonical payload fields: `schema_version`, `algorithm_inventory`, `cases`, `fixtures_sha256`, `git_head`, and `protocol_sha256`. Non-deterministic envelope fields (`manifest_id`, `created_at_utc`, and declared `manifest_content_digest`) are strictly excluded from the serialization preimage.
- **BC-03 (Deep Immutability & Safe Data Types):**  
  `RunManifest` and `RunCaseDescriptor` are immutable frozen dataclasses (`@dataclass(frozen=True)`). Planned benchmark cases and algorithm inventories are stored in immutable tuples; mutable lists, dicts, or live solver objects are rejected. `timeout_seconds` is strictly validated as a positive integer (rejecting booleans).
- **BC-04 (Logical Identity vs Cryptographic Verification vs Equality):**  
  Manifest integrity verification (`verify_manifest`) recomputes the content digest directly from the canonical payload dictionary and compares against the declared digest. Structural equality (`__eq__`) and hashability (`__hash__`) evaluate strictly over the `canonical_identity_tuple()`, preventing equality manipulation via fabricated digests while ensuring distinct plans remain distinct in sets and dictionaries.
- **BC-05 (Structural Safety & Boundary Defense):**  
  Zero solver or oracle imports; zero subprocess, shell, or socket calls; zero filesystem write operations during manifest construction or verification. The `ProtocolGuard` fail-closed security boundary is enforced at initialization.

> [!NOTE]
> **Contract Provenance Boundary:** An independent standalone text file containing the contract text `QIT-M3-WP6-CONTRACT-01 v1.0` is not separately committed in the repository tree. The binding terms, constraints, and behavioral guarantees are operationalized directly through the module specification, `ProtocolGuard` integration, and 33 synthetic test assertions.

---

## 4. BC-04 Architectural Design Decision

The relationship between logical identity, cryptographic verification, and object equality is resolved via the `canonical_identity_tuple()` architecture:

### 4.1 Six Canonical Identity Fields
Logical equivalence and hash value are computed strictly from the immutable 6-tuple:
```python
(
    self.schema_version,
    self.git_head,
    self.protocol_sha256,
    self.fixtures_sha256,
    self.algorithm_inventory,
    self.cases,
)
```

### 4.2 Envelope Exclusion & Anti-Tampering Rationale
- Non-deterministic envelope metadata (`manifest_id`, `created_at_utc`) and the self-referential declared digest (`manifest_content_digest`) are strictly excluded from equality and hash computation.
- **Anti-Manipulation Guarantee:** If equality were determined solely by `manifest_content_digest`, an attacker could inject an identical fabricated digest into structurally different plans to force false equality collisions (`m_a == m_b`). Under `canonical_identity_tuple()`, plans with differing cases, algorithms, or git revisions are guaranteed distinct in Python sets and dictionaries (`m_a != m_b`), regardless of any declared digest string.
- Independent verification (`verify_manifest`) remains the sole cryptographic authority verifying that `compute_canonical_content_digest(manifest.canonical_payload_dict()) == manifest.manifest_content_digest`.

---

## 5. Experimental Plan Inventory (896 Planned Benchmark Cases)

The deterministic manifest engine compiles exactly 896 benchmark execution descriptors across the 32 canonical Task 31B fixtures:

```
Total Planned Cases: 896
├── PRIMARY Execution Cases (416)
│   ├── Deterministic Solvers (CP-SAT, DFS, Greedy): 32 fixtures × 3 solvers × 1 repeat (R=1) = 96 cases
│   └── Stochastic Solver (Randomized Search): 32 fixtures × 1 solver × 10 repeats (R=10) = 320 cases
└── DIAGNOSTIC Timing Jitter Cases (480)
    ├── CP-SAT Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases
    ├── DFS Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases
    ├── Greedy Diagnostic: 32 fixtures × 5 repeats (R_diag=5) = 160 cases
    └── Randomized Search Diagnostic: 0 cases (strictly segregated, R_diag=0)
```

### 5.1 Randomized Search Seed Formula (D-WP6-01)
- Stochastic seeding is strictly governed by approved decision `D-WP6-01`:
  $$\text{Seed}(\text{slot}, \text{repeat}) = 20271101 + 10000 \times \text{slot} + \text{repeat}$$
- Where:
  - $\text{slot} \in [1, 32]$ (Group A: $1 \dots 16$; Group B: $17 \dots 32$).
  - $\text{repeat} \in [0, 9]$ (0-indexed integer).
- Exactly 320 unique seeds are generated (Slot 1: `20281101`–`20281110`; Slot 32: `20591101`–`20591110`).
- Deterministic solvers (CP-SAT, DFS, Greedy) enforce `seed = None`.

---

## 6. Test & Audit Evidence Summary

- **Synthetic Test Suite:** 33 unit and behavioral tests in `experiments/m3/test_benchmark_runner.py` cover Requirements 1–23, BC-01–BC-05, and BC-04 edge cases.
- **Implementation Report:** Relies on the previous Codex implementation outcome declaring **33/33 PASS**.
- **Independent Static Audit:** Antigravity independent static audit resulted in **ACCEPT**.
- **Evidence Reconciliation:** Three historical audit ambiguities were resolved as **CODEX_CORRECT**:
  1. Envelope field exclusion from canonical content preimage.
  2. Separation of `verify_manifest` cryptographic verification from `__eq__`/`__hash__` canonical tuple evaluation.
  3. Primitive integer validation and fail-closed bounds enforcement for `timeout_seconds`.
- **Audit Artifact Disclosure:** Standalone independent audit report files are not tracked in the git repository tree.
- **Freeze Zero-Execution Compliance:** In accordance with freeze governance rules, no test runner or benchmark command was executed during this freeze session.

---

## 7. Track 4 Comparison Protocol Alignment & Documentation Risk

- **Protocol Immutability:** The cryptographic digest of `docs/m3/TRACK4_COMPARISON_PROTOCOL.md` (`a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`) frozen under Gate `G-M3-4A` remains strictly unaltered.
- **D-WP6-01 Seed Documentation:** The randomized search seed formula is formally recorded herein under Gate `G-M3-4B`.
- **Open Documentation Follow-Up:** A prospective administrative erratum or addendum to `docs/m3/TRACK4_COMPARISON_PROTOCOL.md` to reflect the concrete D-WP6-01 seed formula is maintained as an open documentation follow-up item, preventing unauthorized ad-hoc modifications to the frozen G-M3-4A protocol text.

---

## 8. Operational Boundaries & Absolute Prohibitions

During and following Gate `G-M3-4B` freeze execution, the following zero-activity accounting limits are strictly enforced:

| Operational Metric | Authorized Limit | Actual Realized Count | Compliance Status |
| :--- | :---: | :---: | :---: |
| **Real Benchmark Executions** | 0 | 0 | **PASS** |
| **Real Solver Invocations** | 0 | 0 | **PASS** |
| **Real Oracle Validations** | 0 | 0 | **PASS** |
| **Aer Simulations** | 0 | 0 | **PASS** |
| **Circuit Shots** | 0 | 0 | **PASS** |
| **QPU Job Invocations** | 0 | 0 | **PASS** |
| **Tests Executed in Freeze** | 0 | 0 | **PASS** |
| **Remote Git Pushes** | 0 | 0 | **PASS** |
| **Remote Deployments** | 0 | 0 | **PASS** |

### Prohibitions
- **NO REAL SOLVERS / ORACLES:** CP-SAT, DFS, Greedy, and Randomized Search execution engines are not invoked.
- **NO QUANTUM / AER / QPU:** Zero circuit evaluation, simulation, or hardware access.
- **NO WP7:** Work Package 7 (Benchmark Execution & Result Collection) remains strictly unauthorized.
- **NO QUANTUM ADVANTAGE CLAIM:** This freeze establishes mock manifest planning infrastructure only; no quantum advantage or algorithmic superiority is claimed or implied.

---

## 9. Next Gate Governance

- **Current Gate (G-M3-4B / WP6):** `COMPONENT_FROZEN`
- **Next Work Package (WP7):** `NOT_AUTHORIZED / SCOPING_PENDING`
- **Execution Authorization for WP7:** Strictly **`NOT_AUTHORIZED`**. Transition to WP7 or benchmark execution requires explicit, separate human authorization following formal scoping and protocol alignment.
