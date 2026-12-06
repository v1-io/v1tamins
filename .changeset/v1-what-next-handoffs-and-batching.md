---
"v1tamins": minor
---

Upgrade `v1-what-next` with structured cold-handoff briefs, capability-gated fresh-session spawning, and batched/parallel `"go"` runs:

- Separate warm in-thread checkpoints (`Active single-track`, `In-session repeat`, `Multi-track`) from `Cold handoff` briefs (`Goal`, `Context`, `Done looks like`, grounded `Avoid`, `Check your work`, and conditional clarifying questions) while keeping warm checkpoints concise and read-only.
- Add capability-gated fresh-session spawning on confirmation (defaulting to current project and model with target git inspection and worktree-by-default rules, falling back cleanly to a ready-to-paste brief on runtimes without top-level session creation).
- Batch consecutive safe in-thread steps and local checks into one `"go"` run with disclosed native subagent fan-out and strict stop gates before human review, external/irreversible actions, or `explicit_only` skills.
- Declare `selective_implicit` posture and `peer_launch` side effects in `agents/openai.yaml` while keeping checkpoint `allowed-tools` read-only.
