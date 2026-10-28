# QIT Agent Router (Historical / Coordination Subsystem)

> [!IMPORTANT]
> **Kanonik Otorite Uyarısı / Canonical Authority Notice:**
> Bu dosya tarihsel alt-workstream yönlendirmesi içindir. Depodaki tek kanonik giriş noktası ve ajan kuralları kök dizindeki [`/AGENTS.md`](../AGENTS.md) ve [`/PROJECT_INSTRUCTIONS.md`](../PROJECT_INSTRUCTIONS.md) belgeleridir. Güncel proje durumu için daima kök [`/PROJECT_STATE.md`](../PROJECT_STATE.md) dosyasını okuyun.

QIT is a long-term, model-independent hybrid quantum optimization R&D project.

## Start here
1. Read canonical root [`PROJECT_STATE.md`](../PROJECT_STATE.md) (or local [`PROJECT_STATE.md`](PROJECT_STATE.md) for historical M1/M2/M3 R&D context).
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

## Authority and task lifecycle
- The human operator is the final authority.
- The orchestration/review layer scopes tasks and reviews execution results.
- Execution agents are replaceable and do not make project-level decisions; they implement and test only the assigned scope.
- Review outcomes are `ACCEPT`, `REWORK`, or `BLOCKED`.
- GitHub's approved canonical state is authoritative; conversation history is not canonical project memory.
- Meaningful accepted work is not closed until canonical state and documents required by project rules are updated.
- Accepted work is not reopened without new contradictory evidence.
- Pushes, remote mutations, and costly or real-QPU execution require explicit human approval.

## GitHub sequential multi-agent workflow (ChatGPT / Codex / Antigravity MVP)
- Issue titles, PR titles, commits, comments, and reports use Turkish; code symbols, file paths, JSON keys, and status literals remain in their original form.
- Duplicate issues for the same `task_id` are prohibited; search open/closed issues before opening a new one.
- MVP concurrency model is strictly human-dispatched and sequential: each issue stage names a single `target_agent` (`codex` or `antigravity`), while non-target agents remain strictly read-only. Concurrent multi-agent execution is deferred to a future phase.
- GitHub comments and `op_id` tags are audit logs with best-effort deduplication only (not atomic locks or exactly-once guarantees). Never auto-takeover on timeout; reassignment requires human confirmation that the prior agent stopped, an updated target assignment, and clean worktree isolation.
- Never run `git checkout`, `git switch`, `git clean`, `git stash`, or `git reset` in `/home/vest/QIT` without separate human approval and protection review for the 26 excluded local entries and 1,490 M3 files. Approved code/doc changes must use an isolated `git worktree`, a `task/<task-id>-<slug>` branch, and a PR.
- Direct pushes to `main` and agent-initiated or automatic PR merges (`auto-merge`, `gh pr merge`) are strictly prohibited; only the human operator merges after `ACCEPT`. Report `PASS` or hash verification only for checks actually executed in that step.

## Before ending meaningful work
Update the affected workstream state; update `PROJECT_STATE.md` only if project-wide truth changed; record any durable decision/experiment; create a handoff when another chat/agent should continue.
