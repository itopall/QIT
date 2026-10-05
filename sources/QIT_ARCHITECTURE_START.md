# QIT Handoff — Start Architecture Workstream

Date: 2026-10-04
From: Main / Orchestration
To: Architecture

## Objective
Freeze the minimum M1 platform contracts before implementation.

## Required outputs
Define, without broad implementation:
- Problem and instance contract
- Candidate solution / decoded solution contract
- Encoding contract
- Mixer contract
- Algorithm contract
- Backend/evidence contract
- Validator contract
- ExperimentSpec and immutable ExperimentRecord
- ResourceMetrics and SolutionMetrics
- Reproducibility/provenance requirements
- Minimal repository/module boundaries

## Scientific constraints
- Do not assume quantum advantage.
- Evidence classes must remain distinct: CLASSICAL_EXACT, CLASSICAL_HEURISTIC, IDEAL_STATEVECTOR, IDEAL_SHOTS, NOISE_MODEL, TRANSPILED_RESOURCE, REAL_QPU.
- Quantum output remains a candidate until independently validated.
- Statevector success must not be described as QPU success.
- Negative results are valid outcomes.

## Scope boundary
Do not implement the gate-level mixer or IBM Runtime integration in this workstream. Architecture should make those implementations possible and testable.

## Exit gate
Architecture is ready for handoff when Quantum Core and Benchmark can implement against the contracts without inventing missing cross-module semantics.
