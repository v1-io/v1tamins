---
"v1tamins": minor
---

Shift `v1-bigxtha-plugin`, `v1-skilling-it`, `v1-address-review`, and `v1-land-pr` toward executable code, types, linters, and tests over unstructured prose:

- `v1-bigxtha-plugin`: add code-over-prose classification, enforce-first/prune-second rules, load-tier byte auditing (`always-loaded` vs. `on-demand`), and a conditional `references/ablation-eval.md` protocol for blinded A/B/C ablation testing with guardrails against deleting untested on-demand skills.
- `v1-skilling-it`: bundle a stdlib-only portable skill linter (`scripts/lint_skill.py` with `--describe-schema`, portable/Anthropic/OpenAI validation, link/symlink containment, and posture parity checks) with offline unit tests (`scripts/test-lint-skill.py`), and prune duplicated mechanical format checklists from `agent-skills-protocol.md`, `host-anthropic.md`, and `host-openai.md`.
- `v1-address-review` and `v1-land-pr`: bundle a stdlib-only fail-closed PR review operations and readiness CLI (`scripts/pr-review-ops.py` with `describe-schema`, `reply`, `resolve-thread`, `react`, and `audit-ready [--mark-ready]`) with offline unit tests (`scripts/test-pr-review-ops.py`), and replace raw `gh api` mutation snippets and manual readiness audit pseudocode with executable commands.
