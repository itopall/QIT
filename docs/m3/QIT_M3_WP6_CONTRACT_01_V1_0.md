# QIT Milestone M3 / Work Package 6 Binding Specification & Acceptance Contract
## Benchmark Runner & Manifest Engine Foundation (QIT-M3-WP6-CONTRACT-01 v1.0)

**Document Type:** Binding Work Package Specification & Acceptance Contract  
**Contract Identifier:** `QIT-M3-WP6-CONTRACT-01`  
**Version:** `v1.0`  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4B / BENCHMARK_RUNNER_FREEZE`  
**Decision Status:** `COMPONENT_FROZEN`  
**Bound Git HEAD:** `a21f9c256a551dad2e891a82e019b650b317585f`  
**Bound Protocol SHA-256:** `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`  
**Canonical Implementation:** [`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py) (`33a640cd78bd2dfbf2acd9702e42b97a1f0d994de6b13cfa2a30a46510e67ad2`)  
**Canonical Test Suite:** [`experiments/m3/test_benchmark_runner.py`](../../experiments/m3/test_benchmark_runner.py) (`5e470dd38e8f4f535cb8ebcb4463419d5f0c341980c70dacc33442e03ed97db5`)  
**Freeze Record:** [`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md`](G_M3_4B_WP6_FREEZE_RECORD.md)  
**Reference Protocol:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)  
**Approved Erratum:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md`](TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md)  
**Execution Authorization:** WP7 / Benchmark Execution remains strictly **`NOT_AUTHORIZED`**.

---

> [!IMPORTANT]
> **Provenance & Reconstruction Notice:**  
> An independent standalone text file containing the contract text `QIT-M3-WP6-CONTRACT-01 v1.0` was not separately committed to the repository tree prior to the Gate G-M3-4B freeze (as formally disclosed in [`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md#L66-L68`](G_M3_4B_WP6_FREEZE_RECORD.md#L66-L68)).  
> This canonical document has been **reconstructed from frozen implementation and acceptance evidence** ([`experiments/m3/benchmark_runner.py`](../../experiments/m3/benchmark_runner.py), [`experiments/m3/test_benchmark_runner.py`](../../experiments/m3/test_benchmark_runner.py), [`docs/m3/G_M3_4B_WP6_FREEZE_RECORD.md`](G_M3_4B_WP6_FREEZE_RECORD.md), and governing M3 charter and protocol documents).  
> All terms, conditions, data structures, and behavioral invariants below represent authoritative requirements verified in frozen code and synthetic tests. Any clause not directly provable from repository artifacts is explicitly designated as `UNVERIFIED`.

---

## 1. Scope, Purpose, and Zero-Execution Boundary

### 1.1 Purpose
Work Package 6 (WP6) establishes the deterministic experiment planning, manifest construction, serialization, and cryptographic integrity verification engine for Milestone M3 / Track 4 classical solver comparison.

### 1.2 Zero-Execution Boundary
WP6 is strictly a **mock-only planning and manifest verification component**:
- **Zero Real Solver Execution:** Solvers (CP-SAT, DFS, Greedy, Randomized Search) are never executed or invoked.
- **Zero Real Oracle Execution:** Domain oracles (e.g., `check_schedule`) are not invoked.
- **Zero Quantum / Aer Execution:** Zero Qiskit circuit construction, Aer simulation, shot allocation, or QPU job submission.
- **Zero Subprocess / Network Execution:** Zero subprocess, shell, or socket calls.
- **Zero Filesystem Mutation:** Manifest generation and verification operate as pure, in-memory computations without writing files to disk.
- **Work Package 7 Isolation:** Work Package 7 (benchmark execution and telemetry collection) is strictly distinct and remains unauthorized (`NOT_AUTHORIZED`).

---

## 2. Binding Acceptance Conditions (BC-01 through BC-05)

The frozen implementation satisfies five fundamental binding conditions verified through source inspection and synthetic regression tests:

### 2.1 BC-01: Zero Execution Policy & API Minimal Boundary
`BenchmarkRunner` strictly exposes two public methods:
1. `build_manifest() -> RunManifest`
2. `verify_manifest(manifest: RunManifest) -> bool`

**Invariants:**
- No execution interfaces (`execute()`, `solve()`, `run_campaign()`, `run_benchmark()`, `run_mock()`, `simulate_mock_plan()`) exist.
- No arbitrary `Callable` injections or mock execution adapters are accepted.
- Verified in tests: `test_17_no_execution_api_present`, `test_18_no_arbitrary_callable_api`.

### 2.2 BC-02: Canonical Hash Scope & Envelope Partitioning
The cryptographic digest `manifest_content_digest` covers strictly deterministic canonical payload fields:
- `schema_version` (`str`)
- `git_head` (`str`, 40-character hex)
- `protocol_sha256` (`str`, 64-character hex)
- `fixtures_sha256` (`str`, 64-character hex)
- `algorithm_inventory` (`list[str]`)
- `cases` (`list[dict]`, canonical dictionary representations of descriptors)

**Invariants:**
- Non-deterministic envelope metadata (`manifest_id`, `created_at_utc`) and the self-referential declared digest (`manifest_content_digest`) are strictly excluded from the canonical content preimage dictionary (`canonical_payload_dict()`).
- Canonical serialization enforces: UTF-8 encoding, lexicographical key sorting (`sort_keys=True`), compact JSON separators without whitespace (`separators=(",", ":")`), non-ASCII preservation (`ensure_ascii=False`), and strict validation rejecting `NaN`, `Infinity`, and non-primitive objects.
- Verified in tests: `test_09_content_digest_reproducibility`, `test_10_canonical_json_serialization_rules`, `test_23_envelope_dictionary_format`.

### 2.3 BC-03: Deep Immutability & Safe Data Types
All planning data containers are strictly frozen and immutable:
- `RunCaseDescriptor` is a frozen dataclass (`@dataclass(frozen=True)`).
- `RunManifest` is a frozen dataclass (`@dataclass(frozen=True)`).
- Cases and algorithm inventory within `RunManifest` are stored as immutable Python `tuple` instances (`tuple[RunCaseDescriptor, ...]`, `tuple[str, ...]`); mutable lists or dicts are rejected.
- Live `SolverInput` objects or mutable problem representations are never stored in descriptors.
- `timeout_seconds` is strictly validated as a positive primitive integer (canonical value: `30` seconds; boolean values `True`/`False` are rejected).
- `repeat_index` is strictly validated as a non-negative primitive integer (rejecting booleans).
- PRNG seeds are strictly validated integers for Randomized Search and strictly `None` for deterministic algorithms.
- Verified in tests: `test_15_deep_immutability`, `test_05_seed_formula_slot_and_repeat_boundaries`, `test_07_seed_computation_bounds_validation`, `test_21_no_validated_result_produced`, `test_22_unmeasured_costs_not_misrepresented`.

### 2.4 BC-04: Logical Identity vs Cryptographic Verification vs Equality
The architecture resolves the separation between object equality, cryptographic verification, and anti-tampering protection via a three-tier model:

1. **Logical Identity & Equality (`canonical_identity_tuple()`):**
   Equality (`__eq__`) and hashability (`__hash__`) evaluate strictly over the immutable 6-tuple of canonical plan contents:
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
   Envelope metadata (`manifest_id`, `created_at_utc`) and declared digest (`manifest_content_digest`) are completely excluded from equality evaluation.
2. **Anti-Tampering Guarantee:**
   If equality were evaluated via the declared string `manifest_content_digest`, an attacker could inject an identical forged digest into structurally distinct plans to cause false equality collisions (`m_a == m_b`). Under `canonical_identity_tuple()`, plans with differing cases, algorithms, or fixtures are guaranteed distinct (`m_a != m_b`) in Python sets and dictionaries, regardless of any declared digest string.
3. **Cryptographic Verification (`verify_manifest`):**
   Verification independently recomputes the SHA-256 digest from `manifest.canonical_payload_dict()` and validates:
   $$\text{compute\_canonical\_content\_digest}(\text{manifest.canonical\_payload\_dict}()) == \text{manifest.manifest\_content\_digest}$$
   alongside full schema validation, case accounting (896 cases), canonical sort ordering, and seed validation.
- Verified in tests: `test_11`, `test_12`, `test_13`, `test_14`, `test_16`, `test_24`, `test_25`, `test_26`, `test_27`, `test_28`, `test_29`, `test_30`, `test_31`.

### 2.5 BC-05: Structural Safety & Boundary Defense
The module enforces complete architectural isolation:
- **Zero Solver / Oracle Imports:** Static AST parsing confirms zero imports of `ortools`, `qiskit`, `qiskit_aer`, `scipy`, `numpy`, or classical solver implementations.
- **Zero Subprocess / Network Imports:** Static AST parsing confirms zero imports of `subprocess`, `socket`, `http`, `urllib`, `requests`.
- **Zero WP7 Utilities:** No imports of `ResourceGuard`, cgroup managers, `SIGKILL`, or `os.killpg`.
- **Fail-Closed ProtocolGuard:** Initialized with `ProtocolGuard().verify_all()`, validating the Track 4 protocol SHA-256 digest (`a0dc9e8c...`) and bound git HEAD before allowing any manifest construction.
- Verified in tests: `test_19_ast_inspection_zero_solver_or_oracle_imports`, `test_20_no_wp7_resource_guard_dependency`.

---

## 3. Data Contracts & Schema Specification

### 3.1 Canonical Schema Version
- **Authoritative Version:** `1.0.0` (constant `SCHEMA_VERSION = "1.0.0"`).
- Any manifest with `schema_version != "1.0.0"` is rejected fail-closed.

### 3.2 RunCaseDescriptor Data Contract
Each planned benchmark case is defined by an immutable `RunCaseDescriptor`:

| Field Name | Type | Constraints & Semantics | Example / Canonical Value |
| :--- | :--- | :--- | :--- |
| `case_id` | `str` | Format: `{fixture_id}:{algorithm}:{run_type}:{repeat_index:02d}` | `fixture_01:cp_sat:PRIMARY:00` |
| `fixture_id` | `str` | Must belong to `AUTHORIZED_FIXTURES` (32 fixtures) | `fixture_01` |
| `fixture_sha256` | `str` | Exactly 64 hex characters, matching fixture canonical digest | `a1b2c3...` |
| `algorithm` | `str` | Must belong to `CANONICAL_ALGORITHMS` | `cp_sat`, `dfs`, `greedy`, `randomized_search` |
| `run_type` | `str` | Strictly `"PRIMARY"` or `"DIAGNOSTIC"` | `"PRIMARY"` |
| `repeat_index` | `int` | Non-negative integer (not bool); $0$ for deterministic primary, $0..9$ for RS, $0..4$ for diagnostic | `0` |
| `seed` | `int \| None` | Integer $\ge 20271101$ for RS (via D-WP6-01); strictly `None` for others | `20281101` or `None` |
| `timeout_seconds` | `int` | Strictly positive integer (not bool); canonically `30` | `30` |

### 3.3 RunManifest Data Contract
The top-level manifest object comprises:

| Field Name | Type | Scope | Semantics |
| :--- | :--- | :--- | :--- |
| `manifest_id` | `str` | Envelope | Non-deterministic UUID/hash identifier (`manifest-track4-{digest[:16]}`) |
| `manifest_content_digest` | `str` | Envelope | Authoritative SHA-256 hex digest of canonical payload |
| `created_at_utc` | `str` | Envelope | ISO 8601 UTC timestamp of creation |
| `schema_version` | `str` | Payload | Strictly `"1.0.0"` |
| `git_head` | `str` | Payload | 40-character hex string of bound Git commit |
| `protocol_sha256` | `str` | Payload | 64-character hex string of frozen Track 4 protocol |
| `fixtures_sha256` | `str` | Payload | 64-character hex string of Task 31B fixtures manifest |
| `algorithm_inventory` | `tuple[str, ...]` | Payload | Canonical 4-tuple: `("cp_sat", "dfs", "greedy", "randomized_search")` |
| `cases` | `tuple[RunCaseDescriptor, ...]` | Payload | Exactly 896 canonical descriptors in sorted order |

### 3.4 Canonical Case Sorting Order
Cases in `RunManifest.cases` must be sorted deterministically by the 4-tuple key:
$$(\text{fixture\_id}, \text{algorithm}, \text{type\_order}, \text{repeat\_index})$$
Where:
- $\text{fixture\_id}$ is ordered lexicographically (`"fixture_01"` to `"fixture_32"`).
- $\text{algorithm}$ is ordered lexicographically (`"cp_sat"` $<$ `"dfs"` $<$ `"greedy"` $<$ `"randomized_search"`).
- $\text{type\_order}$ maps `"PRIMARY"` to $0$ and `"DIAGNOSTIC"` to $1$ (PRIMARY always precedes DIAGNOSTIC).
- $\text{repeat\_index}$ is ordered numerically ($0 \le \text{repeat\_index} \le 9$).

---

## 4. Benchmark Case Accounting & Seed Derivation (D-WP6-01)

### 4.1 Case Inventory Summary (Exactly 896 Cases)
1. **Total Cases:** Exactly $896$.
2. **PRIMARY Cases ($416$):**
   - Deterministic Solvers (CP-SAT, DFS, Greedy): $32 \times 3 \times 1 = 96$ cases ($R=1$, `seed=None`).
   - Stochastic Solver (Randomized Search): $32 \times 1 \times 10 = 320$ cases ($R=10$, unique seeds).
3. **DIAGNOSTIC Cases ($480$):**
   - CP-SAT: $32 \times 5 = 160$ cases ($R_{\text{diag}}=5$, `seed=None`).
   - DFS: $32 \times 5 = 160$ cases ($R_{\text{diag}}=5$, `seed=None`).
   - Greedy: $32 \times 5 = 160$ cases ($R_{\text{diag}}=5$, `seed=None`).
   - Randomized Search: $0$ cases ($R_{\text{diag}}=0$, strictly segregated).

### 4.2 Randomized Search Seed Formula (D-WP6-01)
$$\text{Seed}(\text{slot}, \text{repeat}) = 20271101 + 10000 \times \text{slot} + \text{repeat}$$
- $\text{slot} \in [1, 32]$: 1-indexed fixture slot.
- $\text{repeat} \in [0, 9]$: 0-indexed repeat index.
- Exactly 320 unique seeds generated across the 32 fixtures.
- Deterministic solvers strictly assign `seed = None`.

---

## 5. Manifest Verification Behavior (`verify_manifest`)

The verification engine executes strict, fail-closed validation returning `True` only if all invariants pass:
1. **Type Check:** Manifest must be an instance of `RunManifest`.
2. **Schema & Environment Check:** `schema_version == "1.0.0"`, `git_head == EXPECTED_GIT_HEAD`, `protocol_sha256 == EXPECTED_PROTOCOL_SHA256`, and `algorithm_inventory == CANONICAL_ALGORITHMS`.
3. **Case Count Check:** `len(manifest.cases) == 896`, `len(primary) == 416`, `len(diagnostic) == 480`.
4. **Case-by-Case Integrity:**
   - Every case is an instance of `RunCaseDescriptor`.
   - No duplicate `case_id` values.
   - Cases are sorted strictly according to the canonical sort key.
   - `timeout_seconds == 30`.
   - Seed validation: RS cases match `compute_rs_seed(slot, repeat)`; non-RS cases have `seed is None`.
5. **Cryptographic Content Digest Match:**
   $$\text{compute\_canonical\_content\_digest}(\text{manifest.canonical\_payload\_dict}()) == \text{manifest.manifest\_content\_digest}$$

If any condition fails, `verify_manifest` returns `False` (or raises a descriptive integrity exception during internal builder operations).

---

## 6. Acceptance Evidence & Verification Status

| Clause / Requirement | Status | Verification Evidence / Provenance |
| :--- | :---: | :--- |
| **BC-01 (Zero Execution Policy)** | **VERIFIED** | Public API restricted to `build_manifest` & `verify_manifest`; tests 17, 18 PASS. |
| **BC-02 (Canonical Hash Scope & Envelope)** | **VERIFIED** | Canonical payload dictionary partition; tests 09, 10, 23 PASS. |
| **BC-03 (Deep Immutability & Safe Types)** | **VERIFIED** | Frozen dataclasses, immutable tuples, primitive integer checks; tests 05, 07, 15, 21, 22 PASS. |
| **BC-04 (Identity vs Verification vs Equality)** | **VERIFIED** | `canonical_identity_tuple()` evaluates 6-tuple; tests 11–14, 16, 24–31 PASS. |
| **BC-05 (Structural Safety & Boundary Defense)** | **VERIFIED** | Zero solver/oracle/network/subprocess imports (AST verified); tests 19, 20 PASS. |
| **D-WP6-01 (Seed Formula & 320 Seeds)** | **VERIFIED** | `compute_rs_seed` matches affine formula; tests 05, 06, 07, 33 PASS. |
| **896 Case Inventory (416 / 480 Partition)** | **VERIFIED** | 416 primary, 480 diagnostic, 0 RS diagnostic; tests 03, 04, 32 PASS. |
| **Canonical Ordering Determinism** | **VERIFIED** | 4-tuple sorting key; tests 08, 14 PASS. |
| **Fail-Closed Manifest Verification** | **VERIFIED** | Recomputed SHA-256 comparison and structural checks; tests 11, 12, 13, 29 PASS. |
| **Original Contract Standalone File** | **RECONSTRUCTED** | Standalone file not committed prior to freeze; reconstructed from frozen code and test evidence. |
| **External Non-Code Stipulations** | **NONE / UNVERIFIED** | No external unverified clauses remain; all documented terms are grounded in verified artifacts. |

---

## 7. Contract Ratification and Operational Boundaries

- **Ratification Status:** Formally recorded and ratified under Gate `G-M3-4B` Documentation Closure (`QIT-M3-G4B-WP6-DOC-CLOSURE-01`).
- **Code Freeze Invariance:** This contract documentation does not modify the frozen WP6 implementation (`experiments/m3/benchmark_runner.py`) or test suite (`experiments/m3/test_benchmark_runner.py`).
- **Next Work Package:** Transition to Work Package 7 (WP7) remains strictly **`NOT_AUTHORIZED`** without separate explicit human approval.
