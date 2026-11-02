# Milestone M3 — Gate G-M3-4A Protocol Freeze Record
## Track 4 Competitive Classical Comparison Protocol Cryptographic Freeze

**Document Type:** Formal Gate Freeze Record  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`  
**Decision:** `PROTOCOL_FROZEN`  
**Authorization:** `HUMAN_APPROVED`  
**Authority Statement:** Human operator has explicitly authorized and confirmed the cryptographic freeze of the Track 4 comparison protocol under Gate G-M3-4A.  
**Approved Protocol Path:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)  
**Approved Protocol SHA-256:** `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`  
**Git Branch:** `main`  
**Git HEAD:** `a21f9c256a551dad2e891a82e019b650b317585f`  
**Freeze Timestamp (UTC):** `2026-10-15T20:32:44Z`  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md), [`docs/m3/M3_ACCEPTANCE_AND_GATES.md`](M3_ACCEPTANCE_AND_GATES.md)  

---

## 1. Scope of Human Approval

The human operator explicitly approved the cryptographic freeze of the Track 4 Comparison Protocol (`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`) at SHA-256 digest `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`.

This authorization:
1. Formally closes the protocol drafting and refinement phase for Track 4 under Gate `G-M3-4A`.
2. Freezes all mathematical definitions, cost accounting rules, experimental boundaries, and pre-registered hypotheses.
3. Applies strictly and exclusively to the approved protocol file version and SHA-256 digest. It does **NOT** authorize any new research experiment, benchmark run, or parameter modification.

---

## 2. Cryptographic Digest Verification

The frozen protocol file was independently verified using two separate cryptographic tools:

| Verification Method | Command Executed | Computed SHA-256 Digest | Status |
| :--- | :--- | :--- | :---: |
| **Method 1 (GNU Coreutils)** | `sha256sum docs/m3/TRACK4_COMPARISON_PROTOCOL.md` | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | **MATCH** |
| **Method 2 (OpenSSL)** | `openssl dgst -sha256 docs/m3/TRACK4_COMPARISON_PROTOCOL.md` | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | **MATCH** |
| **Method 3 (Python hashlib)** | `hashlib.sha256(open(...).read()).hexdigest()` | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | **MATCH** |

---

## 3. Pre-Freeze Methodological Consistency Verification

All mandatory protocol additions and charter alignments have been verified against canonical project requirements:

### 3.1 Hypothesis Consistency (H4.1–H4.3)
- **H4.1 (Classical Exact Dominance):** Verbatim match with [`docs/m3/M3_RESEARCH_CHARTER.md#L91`](M3_RESEARCH_CHARTER.md#L91). Supported if classical exact solvers achieve smaller wall-clock and zero failure rate across 100% (32/32) of fixtures against measured quantum costs ([`TRACK4_COMPARISON_PROTOCOL.md#L315`](TRACK4_COMPARISON_PROTOCOL.md#L315), [`#L327-L334`](TRACK4_COMPARISON_PROTOCOL.md#L327-L334)).
- **H4.2 (Enrichment-to-Practical Advantage Translation):** Verbatim match with [`docs/m3/M3_RESEARCH_CHARTER.md#L92`](M3_RESEARCH_CHARTER.md#L92). Supported if $\mathbb{E}[C_{\text{success}}](\text{QAOA}) > \mathbb{E}[C_{\text{success}}](\text{Classical})$ across $\ge 80\%$ of fixtures where all cost components are empirically measured ([`TRACK4_COMPARISON_PROTOCOL.md#L316`](TRACK4_COMPARISON_PROTOCOL.md#L316), [`#L336-L344`](TRACK4_COMPARISON_PROTOCOL.md#L336-L344)).
- **H4.3 (Scale Extrapolation Boundary):** Verbatim match with [`docs/m3/M3_RESEARCH_CHARTER.md#L93`](M3_RESEARCH_CHARTER.md#L93). Supported if runtime variance and overhead components dominate asymptotic exponents in the $n \le 18$ regime ([`TRACK4_COMPARISON_PROTOCOL.md#L317`](TRACK4_COMPARISON_PROTOCOL.md#L317), [`#L346-L352`](TRACK4_COMPARISON_PROTOCOL.md#L346-L352)).
- **Mandatory Telemetry & INCONCLUSIVE Rule:** If quantum execution costs are unmeasured, telemetry must be recorded as `NOT_MEASURED` and the outcome evaluated as `INCONCLUSIVE`. Inferring algorithmic superiority from unmeasured channels is strictly prohibited ([`TRACK4_COMPARISON_PROTOCOL.md#L320-L322`](TRACK4_COMPARISON_PROTOCOL.md#L320-L322), [`#L332-L334`](TRACK4_COMPARISON_PROTOCOL.md#L332-L334), [`#L342-L344`](TRACK4_COMPARISON_PROTOCOL.md#L342-L344)).

### 3.2 Resource Limit Policy (1 GiB cgroup v2)
- Hard memory ceiling enforced via Linux cgroup v2: $\text{memory.max} = 1073741824 \text{ bytes}$ (1024 MiB / 1 GiB), swap disabled (`memory.swap.max = 0`) ([`TRACK4_COMPARISON_PROTOCOL.md#L258-L264`](TRACK4_COMPARISON_PROTOCOL.md#L258-L264)).
- Pre-execution boundary verification required fail-closed (`RESOURCE_GUARD_INIT_FAILED`) ([`TRACK4_COMPARISON_PROTOCOL.md#L265-L268`](TRACK4_COMPARISON_PROTOCOL.md#L265-L268)).
- Limit violation triggers process group `SIGKILL`, durable recording as `MEMORY_LIMIT_EXCEEDED`, zero credit refund, zero retry, and failed execution classification ([`TRACK4_COMPARISON_PROTOCOL.md#L271-L275`](TRACK4_COMPARISON_PROTOCOL.md#L271-L275)).

### 3.3 Solver Execution Policies (Primary $R=1$ & Diagnostic $R_{\text{diag}}=5$)
- **Primary Benchmark Run ($R=1$):** CP-SAT, DFS, and Greedy canonical benchmark scores, solve statuses, and official runtimes are governed strictly by a single primary run per fixture ([`TRACK4_COMPARISON_PROTOCOL.md#L61-L63`](TRACK4_COMPARISON_PROTOCOL.md#L61-L63), [`#L277-L284`](TRACK4_COMPARISON_PROTOCOL.md#L277-L284)).
- **Diagnostic Timing Jitter ($R_{\text{diag}}=5$):** Mandatory 5-repetition diagnostic profiling to quantify system-level volatility, CPU governor scaling, and cache warmup ($s_{\text{jitter}}$, $\text{CV}_{\text{jitter}}$) ([`TRACK4_COMPARISON_PROTOCOL.md#L285-L296`](TRACK4_COMPARISON_PROTOCOL.md#L285-L296)).
- **Strict Segregation Rule:** Diagnostic jitter repetitions are recorded in a dedicated diagnostic block and must never be averaged into or conflated with primary $R=1$ success metrics or solve rates ([`TRACK4_COMPARISON_PROTOCOL.md#L297-L301`](TRACK4_COMPARISON_PROTOCOL.md#L297-L301)).

### 3.4 Cost Accounting & Separation Rules
- $C_1$ through $C_7$ end-to-end additive partition ($T_{\text{e2e}} = C_{\text{setup}} + C_{\text{dynamic}}$) and anti-double-counting rules for unsuccessful attempts ($C_6$) preserved intact ([`TRACK4_COMPARISON_PROTOCOL.md#L72-L125`](TRACK4_COMPARISON_PROTOCOL.md#L72-L125)).
- Strict separation between classical simulation wall-clock and physical quantum processor execution time preserved intact ([`TRACK4_COMPARISON_PROTOCOL.md#L236-L253`](TRACK4_COMPARISON_PROTOCOL.md#L236-L253)).

---

## 4. Execution Accounting & Compliance Metrics

During Gate `G-M3-4A` freeze preparation and recording, all execution counters strictly satisfy zero-activity constraints:

| Accounting Metric | Permitted / Expected Limit | Actual Count | Compliance Status |
| :--- | :---: | :---: | :---: |
| **Benchmark Runs** | 0 | 0 | **PASS** |
| **Aer Simulations** | 0 | 0 | **PASS** |
| **Circuit Shots** | 0 | 0 | **PASS** |
| **QPU Job Invocations** | 0 | 0 | **PASS** |
| **Git Commits** | 0 | 0 | **PASS** |
| **Git Pushes** | 0 | 0 | **PASS** |
| **Remote Deploys** | 0 | 0 | **PASS** |

---

## 5. Next Gate Governance

- **Next Gate:** `G-M3-4B / BENCHMARK_EXECUTION_AUTHORIZATION`
- **Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**
- **Prerequisite for Gate G-M3-4B:** Requires independent review of benchmark harness implementation and separate, explicit human authorization. No automated or unilateral transition to Gate G-M3-4B is permitted.
