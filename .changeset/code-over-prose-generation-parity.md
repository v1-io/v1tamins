---
"v1tamins": minor
---

Extend Code over Prose to deterministic generation, mutation, and read-write parity across `v1-bigxtha-plugin` and `v1-skilling-it`, and ship matching executable tooling:

- `v1-bigxtha-plugin`: expand `references/architecture.md` to a four-bucket Code over Prose table covering deterministic generation and mutation, add **Read-write parity** ("validator without writer") and **Write-path contract** rules, tighten fresh-agent failure signals in `composition-and-change.md` and `ablation-eval.md`, and bundle a read-only `scripts/plugin_inventory.py` CLI (`--describe-schema`, load-tier byte counts, shared-consumer map, and static read-write parity signals) with offline tests (`scripts/test-plugin-inventory.py`).
- `v1-skilling-it`: introduce the Code over Prose authoring principle directly in `SKILL.md`, align `references/executable-resources.md` and `references/evaluation-and-review.md` around read-write parity and write-path ergonomics, and bundle `scripts/skill_ops.py` (`inspect`, `init`, `upsert-metadata`, `--describe-schema`, inline JSON / `stdin` / file payloads, `--dry-run`, idempotent upserts, optimistic concurrency via `expected_digests`, paired cross-host posture sync, and atomic writes) with offline tests (`scripts/test-skill-ops.py`).
