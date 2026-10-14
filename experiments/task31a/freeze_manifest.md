# QIT — Task 31A: Canonical Protocol Freeze Manifest

**Document Type:** Cryptographic Freeze Manifest  
**Creation Date:** 2026-10-15  
**Canonical Status:** `PROTOCOL_FROZEN / NOT_EXECUTED`  
**Protocol Version:** `v1.0.0-task31a-canonical`  
**Execution Authorization:** Task 31A is documentation and freeze ONLY. Task 31B execution is **`NOT_AUTHORIZED`**.

---

## 1. Cryptographic Protocol Inventory

The following documents constitute the immutable, pre-registered scientific specification for the Task 31 benchmark campaign. The SHA-256 digests below seal these files prior to any fixture generation or experimental execution:

| Document Role | Relative Path | Canonical SHA-256 Digest |
| :--- | :--- | :--- |
| **Preregistration** | [`preregistration.md`](preregistration.md) | `617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de` |
| **Statistical Analysis Plan** | [`statistical_analysis_plan.md`](statistical_analysis_plan.md) | `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc` |
| **Fixture Design** | [`fixture_design.md`](fixture_design.md) | `363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f` |
| **Resource Budget** | [`resource_budget.md`](resource_budget.md) | `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f` |

*(Note on Anti-Self-Referential Integrity: In accordance with protocol guidelines, this manifest document does not record its own hash to prevent recursive paradoxes).*

---

## 2. Cross-Document Parameter Consistency Verification

All four constituent documents have been cross-verified for parameter alignment:

| Parameter Dimension | Preregistration | Statistical Analysis Plan | Fixture Design | Resource Budget | Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total Fixtures ($N$)** | $32$ ($16+16$) | $32$ ($16+16$) | $32$ ($16+16$) | $32$ | **CONSISTENT** |
| **Quantum Config** | $p=1, \gamma=5\pi/8, \beta=15\pi/8$ | $p=1, \gamma=5\pi/8, \beta=15\pi/8$ | N/A (Zero-QAOA) | $p=1$ | **CONSISTENT** |
| **Primary Test** | Exact one-sided Sign Test | Exact one-sided Sign Test | N/A | N/A | **CONSISTENT** |
| **Significance ($\alpha$)** | $\alpha = 0.05$ | $\alpha = 0.05$ | N/A | N/A | **CONSISTENT** |
| **Critical Rejection ($S$)** | $S \ge 22$ | $S \ge 22$ | N/A | N/A | **CONSISTENT** |
| **Zero-Difference Rule** | Non-positive (Fail-closed) | Non-positive (Fail-closed) | N/A | N/A | **CONSISTENT** |
| **Qubit Bound ($n$)** | $n \le 18$ | $n \le 18$ | $n \le 18$ | $n \le 18$ | **CONSISTENT** |
| **Max Attempts/Slot** | 500 attempts | 500 attempts | 500 attempts | 500 attempts | **CONSISTENT** |
| **QAOA Evaluation Budget** | 32 evaluations | 32 evaluations | N/A | 32 evaluations | **CONSISTENT** |
| **Hardware Execution** | Strictly Forbidden | Strictly Forbidden | Strictly Forbidden | 0 jobs / 0 QPU | **CONSISTENT** |

---

## 3. Protocol Status and Next Gate

- **Task 31A Status:** `PROTOCOL_FROZEN / NOT_EXECUTED`
- **Task 31B Status:** `NOT_AUTHORIZED`
- **Integrity Rule:** Any downstream execution of Task 31B must reference this manifest and verify that the constituent SHA-256 digests remain identical.
