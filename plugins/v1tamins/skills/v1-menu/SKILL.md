---
name: v1-menu
description: Use when explicitly choosing which v1tamins skill fits a task. Triggers on "which v1 skill", "v1 menu", or "/v1-menu".
disable-model-invocation: true
allowed-tools:
  - Read
  - Grep
  - Glob
---
# V1 Menu

You don't remember every v1 skill, so ask. Read the user's situation, then point them at the right skill or chain below — recommend one, name the runner-up, and say why. This menu is an index, not documentation: each skill's own `SKILL.md` holds the detail. If the question is what to work on next rather than which skill fits, use `/v1-what-next` (recommends read-only first; launches batches, ticket closes, or fresh sessions only on confirmation).

Skills marked **(explicit)** never fire autonomously — the user must name them. They are the easiest ones to forget, so surface them whenever they fit.

Use `/v1-catch-up` for a short visual recap of what changed since the user's last message and what needs their attention.

## Building something new (idea → shipped)

1. `/v1-interview-me` — office-hours questioning to flesh out an idea before planning. Hands off to `/v1-learning-from-customers` when the question is real demand, or `/v1-diagnosing-constraints` when a stuck process is the real problem.
2. `/v1-prd` — turn the settled idea or ticket into requirements. `/v1-bare-bones` — strip an overscoped plan, diff, PR, skill, or architecture to the smallest useful version. `/v1-strategy-review` — challenge assumptions and ambition before committing.
3. Build: `/v1-implement-unit` **(explicit)** takes one adequately planned ticket through isolated implementation, fresh review-board cycles, and a mergeable PR. For manual work, drive `/v1-write-tests` for new coverage and `/v1-refine` before calling it done. For anything people see (UI, pages, components, slides, diagrams), `/v1-taste-buds` reads the existing design first, offers variants to pick from when the look is open, and can critique without editing.
4. Ship: `/v1-land-pr` **(explicit)** commits, pushes, and opens or reuses a
   PR, then follows CI through review readiness. `/v1-pr-description` writes
   a visual-first title and body. `/v1-prove-work` records browser evidence
   after explicit capture confirmation.

## Reviewing code

- `/v1-deep-review` — review a branch or PR (code, docs, or config) for merge risk and structural maintainability.
- `/v1-review-board` **(explicit)** — propose current peers/models first, wait for a roster, then run a read-only multi-agent ledger.
- `/v1-address-review` — resolve review comments that already exist.
- `/v1-phone-a-friend` **(explicit)** — propose one current OAuth-backed counterpart and wait for approval before launching it.

## Diagnosing problems

- `/v1-debug` — root-cause diagnosis of any observable expected-versus-actual gap (code or not).
- `/v1-diagnosing-constraints` — Theory of Constraints when throughput, queues, or WIP are the problem.
- `/v1-designing-habit-systems` — design or diagnose a habit, routine, or cadence that fails to stick.

## Fixing and improving code

- Broken: `/v1-fix-tests` (failing suite), `/v1-e2e-testing` (browser/E2E and flakes).
- Working but rough: `/v1-refine` (quality pass / deslop / hindsight rewrite on the diff or named files).

## Research and analysis

- `/v1-figure-it-out` — check the deciding facts behind an ambiguous request or claim and prepare a reply or next move.
- `/v1-deep-research` — multi-source research report. `/v1-autoresearch-skill` **(explicit)** — autonomous optimize-measure-keep loop against a measurable target.
- `/v1-learning-from-customers` — demand evidence and discovery. `/v1-testing-prototypes` — user tests for prototypes.
- `/v1-reviewing-data-graphics` — audit charts and dashboards. `/v1-reviewing-usability` — review a UI or flow for user error.

## Communicating and documenting

- `/v1-skin-suit` — draft or lightly edit natural prose for its reader and channel while preserving meaning and requested voice.

- `/v1-stickify` — make copy memorable. `/v1-html-it` — self-contained HTML page, report, or interactive PR walkthrough. `/v1-md2docs` **(explicit)** — markdown to Google Doc.
- `/v1-explainer-video` — narrated animated explanation of a concept, process, or PR using your available renderer and speech provider.
- `/v1-docs-freshness` — sync docs after changes.

## Working on skills and prompts

- `/v1-bigxtha-plugin` — design or audit an Agent Skills plugin as a system: capability owners, shared resources, handoffs, and change impact. For requested local fixes, it uses the individual authoring owner and retains plugin-level verification.
- `/v1-skilling-it` — manage an Agent Skill from Canonical Source creation, editing, audit, and validation through separately gated packaging, installation, or publication. `/v1-canon2skill` — mine source material for candidate skill ideas before authoring. `/v1-goldpan` **(explicit)** — pan recent PRs and sessions for compound-worthy lessons.
- `/v1-prompt-engineering` — work on general prompts, system prompts, hooks, or sub-agent briefs for any model or host, including GPT-5.5 and OpenRouter specifics; use `/v1-skilling-it` when the artifact is an Agent Skill.
- `/v1-shared-language` — extract a domain glossary from the conversation.
