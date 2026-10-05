# Handoff — Architecture closure

Date: 2026-10-05
From: Architecture / main orchestration
To: Quantum Core, Benchmark and future maintainers
Status: ACCEPTED

The M1 Architecture design gate is closed. Read `../QIT_ARCHITECTURE_M1_SPEC.md` (SHA-256 `9d1e58f4a41ac1d54739ddd000ac523d4bdf08f973f0ed7796937cb947b56b1e`), `../decisions/DEC-0001-m1-architecture-contracts.md`, and `../workstreams/architecture/STATE.md`. The accepted spec's old pre-acceptance wording is retained as reviewed text; the current status is in the state and decision records.

Quantum Core owns the concrete mixer/operator specification and subsequent gate-level verification. Benchmark owns the M1 instance and fair comparison protocol, which can be prepared in parallel. Use the same Problem/Instance, Encoding and independent Validator contracts. Keep evidence classes, raw candidates, failed/partial runs and resource costs explicit.

This closure does not complete M1. No gate-level mixer, benchmark result or IBM Runtime integration was delivered by Architecture. IBM QPU remains blocked by the Quantum Core gate-level circuit and Benchmark protocol.
