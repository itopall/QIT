# QIT Agent Router

QIT is a long-term, model-independent hybrid quantum optimization R&D project.

## Start here
1. Read `PROJECT_STATE.md`.
2. Identify the active workstream and read only its `workstreams/<name>/STATE.md`.
3. Read decisions/experiments only when required by the task.
4. Do not infer unrecorded results from chat history.

## Scientific rules
- Never assume quantum advantage.
- Keep exact/classical, ideal statevector, shot-based ideal, noise-model, transpiled-circuit, and real-QPU evidence explicitly separate.
- A quantum output is a candidate until independently decoded and validated.
- Report negative results and failed hypotheses.
- Do not upgrade a hypothesis/prototype to VALIDATED without reproducible evidence.

## Project-state rules
- `PROJECT_STATE.md` is the canonical cross-workstream current state, not a diary.
- Workstream `STATE.md` files contain current local state and next gate.
- Durable rationale belongs in `decisions/`.
- Reproducible measurements belong in `experiments/`.
- Cross-chat/agent transfer belongs in `handoffs/`.
- Keep documents concise; use progressive disclosure rather than loading the entire project.

## Agent replacement
Documentation must be understandable by ChatGPT, Codex, Claude Code, other AI agents, and human engineers without access to prior chats. Avoid model-specific hidden assumptions.

## Before ending meaningful work
Update the affected workstream state; update `PROJECT_STATE.md` only if project-wide truth changed; record any durable decision/experiment; create a handoff when another chat/agent should continue.
