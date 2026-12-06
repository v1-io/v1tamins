---
"v1tamins": minor
---

Upgrade `v1-what-next` with self-contained checkpoint offers, structured cold-handoff briefs, capability-gated fresh-session launches, and batched/parallel `"go"` runs:

- Simplify mode selection to two orthogonal questions (where to look: current thread vs. project backlog; who executes: this session, a fresh session, or the user) and move cold-handoff templates, launch preflight, and examples into conditional `references/cold-handoff.md` so routine warm checkpoints stay lean.
- Make the visible Turn 1 offer carry the execution contract for Turn 2 (`"go"` or named handles) without assuming the skill stays loaded across turns, and require re-verifying target checkout state, base branch, and required inputs before every launch.
- Batch consecutive safe in-thread steps and local checks into one `"go"` pass with one clear worker-isolation rule (shared checkout for read-only workers; isolated worktrees for parallel writers when supported, otherwise sequential edits), strict stop gates before human review, external writes, or `explicit_only` skills, and idempotent/readback recovery for lost launch replies.
- Apply the same readiness gate to direct launches and manual paste (holding overnight/unattended briefs until blocking unknowns are resolved), update `v1-menu` and `README.md`, narrow `allowed-tools` to `Read`/`Grep`/`Glob` (removing blanket `Bash` pre-approval), and declare `selective_implicit` with `peer_launch` and `external_write` side effects in `agents/openai.yaml`.
