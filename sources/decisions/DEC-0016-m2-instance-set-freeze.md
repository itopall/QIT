# DEC-0016 — M2 Instance Set Freeze (INSTANCE_SET_FREEZE Gate)

Status: ACCEPTED
Decision date: 2026-10-06
Authority: Main Orchestration Benchmark Review
Scope: Milestone 2 (M2) Deterministic Instance Set Cryptographic Sealing (Stage 3 Freeze)

---

## 1. Decision Summary

Accept and cryptographically seal the canonical M2 benchmark instance library in `../QIT_M2_INSTANCES.json`. This completes **M2 Stage 3 (INSTANCE_SET_FREEZE) ONLY**.

Canonical artifacts sealed by this decision:
- Canonical Instance Catalog: `../QIT_M2_INSTANCES.json`
- Manifest Canonical Serialization ID: `qit-m2-canonical-instances-json-v1`
- Manifest SHA-256 Digest (`INSTANCES_MANIFEST_SHA256`):
  **`3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`**
- Stage 2 Generation Audit Trail: `../experiments/m2_stage2_generation/generation_log.json`
- Stage 2 Candidate Payloads: `../experiments/m2_stage2_generation/candidate_accepted_payloads.json`
- Stage 2 Independent Validation Report: `../experiments/m2_stage2_generation/independent_validation_report.json`

This decision authorizes **NO** DEV execution or parameter tuning (Stage 4), **NO** EVAL execution (Stage 6), and **NO** hardware dispatch (Stage 9).

---

## 2. Cryptographic Serialization & Digest Contract

The canonical serialization rule `qit-m2-canonical-instances-json-v1` is defined as:
1. UTF-8 encoding without byte-order mark (BOM).
2. ASCII key ordering (`sort_keys=True`) recursively at all JSON object levels.
3. Compact delimiters without extraneous whitespace: `","` (comma) and `":"` (colon) via `separators=(',', ':')`.
4. Standard ASCII escaping with `ensure_ascii=True`.
5. Non-standard numeric values (`NaN`, `Infinity`, `-Infinity`) strictly disallowed (`allow_nan=False`).
6. No volatile execution timestamps or non-deterministic fields inside digest payloads.
7. SHA-256 hash computed over exact raw wire bytes.

### 2.1 Per-Instance Digest Scope
Each instance's `instance_digest` is the SHA-256 hash of its canonical instance dictionary excluding only the `instance_digest` key itself. All 25 per-instance digests are unique, verifiable, and sealed within `../QIT_M2_INSTANCES.json`.

### 2.2 Manifest Digest Scope
The overall manifest digest `INSTANCES_MANIFEST_SHA256` is the SHA-256 hash of the complete canonical wire bytes of `../QIT_M2_INSTANCES.json`.

---

## 3. 25-Slot Instance Resolution & Digest Catalog

| Slot ID | Canonical Instance ID | Set | $N$ | Band | Capacities | Accepted Seed | Exact $f^*$ | Per-Instance SHA-256 Digest |
|---|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | `ra_n3_medium_s20271011` | DEV | 3 | MEDIUM | (1, 1, 1) | 20271011 | 16 | `51c1adbccd501af0ccf238467ec3df6b57270d1974b31ee826da89cf268ef53c` |
| `SLOT-DEV-N3-MED-02` | `ra_n3_medium_s20261012` | DEV | 3 | MEDIUM | (1, 1, 1) | 20261012 | 6 | `060c098dc278d5ad76cb71b0e4de990f6551d0d371bd5947fb8a120a7223d13e` |
| `SLOT-DEV-N4-HIGH-01` | `ra_n4_high_s20261013` | DEV | 4 | HIGH | (1, 1, 1) | 20261013 | 27 | `6b0aa80e347189d071c087cd2d61ea895cf977ae8212fc4dd9f3f2076a76f2fc` |
| `SLOT-DEV-N4-MED-01` | `ra_n4_medium_s20281014` | DEV | 4 | MEDIUM | (2, 1, 1) | 20281014 | 17 | `3474cb0904a45c2a4debadc1f18fa9fc867bcc94939ecbb6aa7addff27ad315f` |
| `SLOT-EVAL-N3-LOW-01` | `ra_n3_low_s20261021` | EVAL | 3 | LOW | (2, 1, 1) | 20261021 | 17 | `ba78deb7ac04373bc73b992e74a891a4c77dd8f88cdd6a7793a4409e9fd6c1e4` |
| `SLOT-EVAL-N3-LOW-02` | `ra_n3_low_s20261022` | EVAL | 3 | LOW | (2, 1, 1) | 20261022 | 7 | `80fd1eec1815dfd24c80e509c621a7fa8d6f516de4cee9037a93c695932ee492` |
| `SLOT-EVAL-N3-MED-01` | `ra_n3_medium_s20271021` | EVAL | 3 | MEDIUM | (1, 1, 1) | 20271021 | 5 | `d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df` |
| `SLOT-EVAL-N3-MED-02` | `ra_n3_medium_s20261022` | EVAL | 3 | MEDIUM | (1, 1, 1) | 20261022 | 10 | `4ebb12b65f75c7e38b30a1eccdd28bd98bd2d261b8c35f4ae951686b83dc1448` |
| `SLOT-EVAL-N4-HIGH-01` | `ra_n4_high_s20261021` | EVAL | 4 | HIGH | (1, 1, 1) | 20261021 | 24 | `2933d8be67d13d6c33e3e7ae9b4d8b2c019d84450282ce58ff728d8528c2374c` |
| `SLOT-EVAL-N4-HIGH-02` | `ra_n4_high_s20261022` | EVAL | 4 | HIGH | (1, 1, 1) | 20261022 | 18 | `969fe1612503c179c9b7f9a5b7f32cea1cc3c58bb4f94eab366afa487987bb4f` |
| `SLOT-EVAL-N4-LOW-01` | `ra_n4_low_s20281021` | EVAL | 4 | LOW | (2, 2, 2) | 20281021 | 6 | `371bad859240f142ec6ebbdd39cbb634ef4d94353fab2ec48499bb11a460983c` |
| `SLOT-EVAL-N4-LOW-02` | `ra_n4_low_s20261022` | EVAL | 4 | LOW | (2, 2, 2) | 20261022 | 11 | `12734850ef5fa7ee658c1bbe2debd5ba09eb1d75a421dbff468edfbb286e5a34` |
| `SLOT-EVAL-N4-MED-01` | `ra_n4_medium_s20271021` | EVAL | 4 | MEDIUM | (2, 1, 1) | 20271021 | 11 | `3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301` |
| `SLOT-EVAL-N4-MED-02` | `ra_n4_medium_s20261022` | EVAL | 4 | MEDIUM | (2, 1, 1) | 20261022 | 11 | `c85355a83fff815617d941552c3dfe28d54b60a5ce2c381c9ce13778761fa518` |
| `SLOT-EVAL-N5-HIGH-01` | `ra_n5_high_s20261021` | EVAL | 5 | HIGH | (1, 1, 1) | 20261021 | 32 | `07338ba87b65cef8c3318af33eda2415e33e26cc257bcdef1c78ca29bb35f24f` |
| `SLOT-EVAL-N5-HIGH-02` | `ra_n5_high_s20261022` | EVAL | 5 | HIGH | (1, 1, 1) | 20261022 | 29 | `7ec554db12da0b67ff8db89c502d9c3ff5ddba44aa6ab67616deca00a2d39af3` |
| `SLOT-EVAL-N5-LOW-01` | `ra_n5_low_s20261021` | EVAL | 5 | LOW | (3, 2, 2) | 20261021 | 19 | `7217656cdfaaa7810a3b7eec60612cd63cb4ae245cf4466cd94ec815b17a82a5` |
| `SLOT-EVAL-N5-LOW-02` | `ra_n5_low_s20321022` | EVAL | 5 | LOW | (3, 2, 2) | 20321022 | 16 | `3ff229ba737da542d01b8104176a9a8cb114baf681803a69cea2a9e293640a60` |
| `SLOT-EVAL-N5-MED-01` | `ra_n5_medium_s20261021` | EVAL | 5 | MEDIUM | (2, 2, 1) | 20261021 | 20 | `da229d8b7088d4e79e09fb85540ea2edeac89b664d161b82261b39cb32dc297b` |
| `SLOT-EVAL-N5-MED-02` | `ra_n5_medium_s20261022` | EVAL | 5 | MEDIUM | (2, 2, 1) | 20261022 | 13 | `ecd73627df2b5c5f5f893f7c74b2016f73dbb06f6ef3c90b33da1009a0f89b8e` |
| `SLOT-EVAL-N6-HIGH-01` | `ra_n6_high_s20271021` | EVAL | 6 | HIGH | (2, 1, 1) | 20271021 | 36 | `e5c8136481021e704e2970676dd7ad38cae61fe9cd466aff539d9baaa9e6953c` |
| `SLOT-EVAL-N6-HIGH-02` | `ra_n6_high_s20271022` | EVAL | 6 | HIGH | (2, 1, 1) | 20271022 | 32 | `ce5619b2972351e9bd70950679e99b9ffa709b12dc54598afc533f547dd4a3a5` |
| `SLOT-EVAL-N6-MED-01` | `ra_n6_medium_s20261021` | SCALING | 6 | MEDIUM | (2, 2, 2) | 20261021 | 22 | `a5f805e488a8d5e4944fc0d78d527defd593d668abdb41fe8c0cf680f1472e3c` |
| `SLOT-EVAL-N7-MED-01` | `ra_n7_medium_s20281021` | SCALING | 7 | MEDIUM | (3, 2, 2) | 20281021 | 13 | `81cc96434ce5b80db535333930e36550c22029ccbf328f3d024f422d3829db10` |
| `SLOT-EVAL-N8-MED-01` | `ra_n8_medium_s20271021` | SCALING | 8 | MEDIUM | (3, 3, 2) | 20271021 | 26 | `ef77e3feaaca5fbb6c7c46814af77d1fa00bd358f97aaebe81642730f6c2b89e` |

---

## 4. REAL_QPU Target Slot Binding

The two physical execution target slots pinned by metadata during Stage 1 architecture freeze resolve deterministically to their canonical instance IDs and digests:
1. **`SLOT-EVAL-N3-MED-01`** (Anchor Target):
   - Canonical Instance ID: `ra_n3_medium_s20271021`
   - Accepted Seed: `20271021`
   - Instance Digest: `d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df`
   - Provenance: Initial seed `20261021` -> Attempt 1 rejected by G4 -> Attempt 2 passed all gates.
2. **`SLOT-EVAL-N4-MED-01`** (Scaling Target):
   - Canonical Instance ID: `ra_n4_medium_s20271021`
   - Accepted Seed: `20271021`
   - Instance Digest: `3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301`
   - Provenance: Initial seed `20261021` -> Attempt 1 rejected by G4 -> Attempt 2 passed all gates.

No outcome-based substitution occurred.

---

## 5. DEV/EVAL Firewall & Operational Boundaries

1. **Firewall Enforcement**:
   - `SLOT-DEV-*` (4 instances) become eligible for Stage 4 DEV profiling only after adoption of this decision.
   - `SLOT-EVAL-*` (18 evaluation + 3 scaling instances) remain **SEALED / LOCKED** behind the EVAL firewall.
   - EVAL instance cost matrices, ground-truth structures, or parameter landscapes must never be used to guide parameter tuning or transpiler selection in Stage 4 or Stage 5.
2. **Hardware Execution**:
   - REAL_QPU execution remains strictly **PROHIBITED** pending explicit Stage 8 human review and approval.
3. **Immutability**:
   - The instance catalog `../QIT_M2_INSTANCES.json` and its constituent instances are permanently frozen. Any modification invalidates the manifest digest and breaches benchmark integrity.

---

## 6. Next Gate

`STAGE_4_DEV_EXECUTION_AND_PROFILING_PENDING`
