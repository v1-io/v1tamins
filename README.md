# v1tamins

```
██╗   ██╗  ██╗ ████████╗ █████╗ ███╗   ███╗██╗███╗   ██╗███████╗
██║   ██║ ███║ ╚══██╔══╝██╔══██╗████╗ ████║██║████╗  ██║██╔════╝
██║   ██║ ╚██║    ██║   ███████║██╔████╔██║██║██╔██╗ ██║███████╗
╚██╗ ██╔╝  ██║    ██║   ██╔══██║██║╚██╔╝██║██║██║╚██╗██║╚════██║
 ╚████╔╝   ██║    ██║   ██║  ██║██║ ╚═╝ ██║██║██║ ╚████║███████║
  ╚═══╝    ╚═╝    ╚═╝   ╚═╝╚═╝     ╚═╝╚═╝╚═╝  ╚═══╝╚══════╝
```

**Small, reusable skills for healthier AI-assisted development.**

v1tamins is an open-source plugin for [Claude Code](https://claude.ai/code) and
[Codex](https://openai.com/codex/). It packages 25 focused skills for planning,
debugging, reviewing, shipping, research, documentation, and product work. Use
one skill for a specific job or combine several into a repeatable workflow.

Built in the open by Version1 and Humm.

[![Pharmaceutical skill factory staffed throughout by uncanny robots in human skin suits, from orders and R&D through production, repair, QA, packing, and shipping](docs/assets/v1tamins-system-cutaway.png)](docs/assets/v1tamins-system-cutaway.imagegen.md)

The image treats v1tamins as a working skill pharmacy: useful formulations are
developed, tested, repaired, inspected, packaged, delivered, and improved from
feedback. Robots wearing uncanny human skin suits throughout the factory represent
Skin Suit’s natural-writing skill. The [generation record](docs/assets/v1tamins-system-cutaway.imagegen.md)
keeps the exact prompt and visual mapping for future revisions.

## Why it exists

AI coding agents often fail in familiar ways:

- A vague request becomes a large solution to the wrong problem.
- A plausible bug fix treats the symptom, not the cause.
- Working code gains extra abstractions, fallbacks, and complexity.
- Finished work stalls during review, proof, and pull-request hand-off.
- Useful lessons stay trapped in one session and get rediscovered later.

Each v1tamin addresses one bounded job. The skills stay small enough to choose
deliberately and useful enough to compose.

> [!TIP]
> If you do not know which skill to use, invoke `/v1-menu` in Claude Code or
> `$v1-menu` in Codex. It is the explicit index for the complete collection.

## Install

v1tamins ships as one plugin package for both runtimes. The installed skill
names use the `v1-` prefix, such as `v1-debug` and `v1-deep-review`, to avoid
collisions with other skills. Invoke a skill as `/v1-debug` in Claude Code or
`$v1-debug` in Codex.

### Claude Code

Run these commands inside Claude Code:

```text
/plugin marketplace add v1-io/v1tamins
/plugin install v1tamins@v1tamins
```

For local plugin development, replace `v1-io/v1tamins` with the path to your
checkout.

### Codex

Add the marketplace from a terminal:

```bash
codex plugin marketplace add v1-io/v1tamins
```

Then install or enable `v1tamins` in the Codex plugin UI. For local plugin
development, replace `v1-io/v1tamins` with the path to your checkout.

### Try it

Name a skill when you want a specific workflow. These examples use Claude Code's
`/`; in Codex, type `$` instead.

```text
/v1-debug trace why this test fails only in CI
/v1-deep-review review this branch before I merge it
/v1-figure-it-out check whether CSV exports include archived records and draft a reply
/v1-what-next what should we work on next
/v1-menu help me choose a skill
```

You can also describe the job in plain language. The runtime can pick any skill
that isn't marked **explicit** below.

## How it works

The repository is a configuration distribution project, not an application.
What it ships is skill guidance, routing metadata, helper assets, and plugin
manifests.

```mermaid
flowchart LR
  Author[Contributors edit one canonical skill] --> Source[plugins/v1tamins/skills]
  Source --> Validate[Static packaging checks]
  Validate --> Package[One plugin package]
  Package --> Claude[Claude Code manifest]
  Package --> Codex[Codex manifest]
  Claude --> Select[Runtime selects or opens a skill]
  Codex --> Select
  Select --> Body[Full SKILL.md workflow loads]
```

- **One source.** Both runtimes load the same files from
  `plugins/v1tamins/skills/v1-<name>/`.
- **Short descriptions.** A runtime picks a skill from its description before it
  loads the full `SKILL.md`, so descriptions hold only the purpose and natural
  trigger phrases.
- **A declared posture.** Each skill says whether the runtime may select it.
- **Two kinds of checks.** The validator covers packaging. A live check covers
  how a skill behaves.

## Skills

### Plan and decide

| Skill | Use it when |
| --- | --- |
| [`/v1-what-next`](plugins/v1tamins/skills/v1-what-next/SKILL.md) | You want a plan: what to start now, what to queue, and what needs you. |
| [`/v1-catch-up`](plugins/v1tamins/skills/v1-catch-up/SKILL.md) | You want a short visual recap of what changed and what needs you. |
| [`/v1-interview-me`](plugins/v1tamins/skills/v1-interview-me/SKILL.md) | An idea, ticket or feature needs questions before anyone builds it. |
| [`/v1-bare-bones`](plugins/v1tamins/skills/v1-bare-bones/SKILL.md) | A plan, diff, skill or architecture is bigger than it needs to be. |
| [`/v1-prd`](plugins/v1tamins/skills/v1-prd/SKILL.md) | A settled idea needs a product requirements document. |

### Build and debug

| Skill | Use it when |
| --- | --- |
| [`/v1-debug`](plugins/v1tamins/skills/v1-debug/SKILL.md) | Something is wrong and you need a tested cause. |
| [`/v1-taste-buds`](plugins/v1tamins/skills/v1-taste-buds/SKILL.md) | A UI, page, slide or diagram needs designing, restyling or a critique. |
| [`/v1-refine`](plugins/v1tamins/skills/v1-refine/SKILL.md) | Working code is rougher than it should be. |

### Review

| Skill | Use it when |
| --- | --- |
| [`/v1-deep-review`](plugins/v1tamins/skills/v1-deep-review/SKILL.md) | A PR or branch needs checking for merge risk and maintainability. |
| [`/v1-review-board`](plugins/v1tamins/skills/v1-review-board/SKILL.md) | **Explicit.** Several models should review one change independently. |
| [`/v1-phone-a-friend`](plugins/v1tamins/skills/v1-phone-a-friend/SKILL.md) | **Explicit.** You want a read-only second opinion from another model. |
| [`/v1-reviewing-usability`](plugins/v1tamins/skills/v1-reviewing-usability/SKILL.md) | A UI or flow may confuse people. |
| [`/v1-reviewing-data-graphics`](plugins/v1tamins/skills/v1-reviewing-data-graphics/SKILL.md) | A chart, dashboard or metric may mislead people. |

### Ship

| Skill | Use it when |
| --- | --- |
| [`/v1-pr-description`](plugins/v1tamins/skills/v1-pr-description/SKILL.md) | A PR needs a clear title, visual summary, evidence and risks. |
| [`/v1-land-pr`](plugins/v1tamins/skills/v1-land-pr/SKILL.md) | **Explicit.** A branch needs a PR, passing checks and review readiness. |
| [`/v1-address-review`](plugins/v1tamins/skills/v1-address-review/SKILL.md) | A PR has review comments to resolve. |

### Research and communicate

| Skill | Use it when |
| --- | --- |
| [`/v1-figure-it-out`](plugins/v1tamins/skills/v1-figure-it-out/SKILL.md) | An unclear request or claim needs checked facts and a ready reply. |
| [`/v1-deep-research`](plugins/v1tamins/skills/v1-deep-research/SKILL.md) | A complex question needs many sources. |
| [`/v1-skin-suit`](plugins/v1tamins/skills/v1-skin-suit/SKILL.md) | Writing should sound natural, from notes or an existing draft. |
| [`/v1-html-it`](plugins/v1tamins/skills/v1-html-it/SKILL.md) | A report, prototype or walkthrough works best as one HTML page. |
| [`/v1-explainer-video`](plugins/v1tamins/skills/v1-explainer-video/SKILL.md) | A concept, process or PR deserves a narrated animation. |

### Work on skills

| Skill | Use it when |
| --- | --- |
| [`/v1-menu`](plugins/v1tamins/skills/v1-menu/SKILL.md) | **Explicit.** You want help choosing a skill. |
| [`/v1-canon2skill`](plugins/v1tamins/skills/v1-canon2skill/SKILL.md) | A book, PDF, article or set of notes may contain skill ideas. |
| [`/v1-skilling-it`](plugins/v1tamins/skills/v1-skilling-it/SKILL.md) | You are creating, editing or auditing a skill. |
| [`/v1-bigxtha-plugin`](plugins/v1tamins/skills/v1-bigxtha-plugin/SKILL.md) | You are designing or auditing a whole skill plugin. |

### Common paths

| Goal | Chain |
| --- | --- |
| Idea to reviewed plan | `/v1-interview-me` → `/v1-bare-bones` → `/v1-prd` |
| Bug to verified fix | `/v1-debug` → `/v1-refine` → `/v1-deep-review` |
| PR to ready for review | `/v1-deep-review` → `/v1-address-review` → `/v1-land-pr` |

Start with the smallest skill that fits the job.

## Routing and safety boundaries

Every skill declares one invocation posture:

| Posture | Meaning |
| --- | --- |
| `implicit` | The runtime may select and invoke it for ordinary local work. |
| `selective_implicit` | The runtime may select it, but costly or high-impact actions remain separately gated. |
| `explicit_only` | A human or named automation must invoke it directly. |

A description does not select a skill every time. To load one reliably for a
kind of work, add a routing line to your own agent instructions (`AGENTS.md`
or `CLAUDE.md`). For example:

```markdown
- Visual design, UI, or frontend work: load `v1-taste-buds` before the first visual decision.
```

There is no supported `agent-only` posture. Parent workflows such as
`/v1-review-board` and `/v1-land-pr` stay explicit even when their child
skills are available for implicit use.

Some skills can push Git changes, launch peer agents, capture screenshots, or
update external systems. Their metadata records those side effects, but
metadata does not replace user approval or host permissions. Read the selected
skill before allowing a consequential action.

> [!WARNING]
> `/v1-land-pr` can keep a new pull request in draft while it runs CI and
> review hand-off, then mark it ready for review. It does not merge the PR or
> update an external tracker unless the repository has a configured tracker and
> the user explicitly requests that hand-off.

## Repository map

```text
v1tamins/
├── .agents/plugins/                 # Codex marketplace manifest
├── .agents/skills/verify-v1tamins/    # Focused local verification workflow
├── .claude/skills/                   # Link to the same verification skill
├── .claude-plugin/                  # Claude Code marketplace manifest
├── plugins/v1tamins/                # Shared plugin package
│   ├── .claude-plugin/              # Claude Code plugin manifest
│   ├── .codex-plugin/               # Codex plugin manifest
│   └── skills/v1-*/                 # Canonical distributed skill sources
├── scripts/                         # Packaging checks and offline helper tests
├── GLOSSARY.md                      # Project terminology
└── AGENTS.md                        # Contribution and agent rules
```

## Contributing

This is a public repository. Keep every contribution reusable and public-safe:
do not commit secrets, private customer or project names, internal links,
account identifiers, proprietary timelines, or absolute local paths.

For a new or changed skill:

1. Check [`.out-of-scope/`](.out-of-scope/) for a prior decision.
2. Edit the source under `plugins/v1tamins/skills/v1-<name>/`, using
   [`/v1-skilling-it`](plugins/v1tamins/skills/v1-skilling-it/SKILL.md) for one
   skill or [`/v1-bigxtha-plugin`](plugins/v1tamins/skills/v1-bigxtha-plugin/SKILL.md)
   when the change crosses skills. [AGENTS.md](AGENTS.md) holds the metadata rules.
3. If you add, rename, remove or change the posture of a skill, update
   [`v1-menu`](plugins/v1tamins/skills/v1-menu/SKILL.md) and the tables above.
4. Add a changeset with `npx changeset`.
5. Run the checks below, review the diff for private details, and open a pull
   request.

GitHub Issues are the public [issue tracker](docs/agents/issue-tracker.md).

### Checks

```bash
npm ci --no-audit --no-fund                 # once, for changesets
scripts/validate-plugin.py --verbose        # packaging, metadata, links, menu, portability
for test in scripts/test-*.py; do python3 "$test" || break; done   # offline tests
```

CI runs the same commands. They show that the package is consistent, not that a
skill behaves well. For changes to loading, invocation, routing or behavior, use
the project's [verify-v1tamins](.agents/skills/verify-v1tamins/SKILL.md) skill to
run a live check. It keeps its evidence under the ignored `.v1tamins/verify/`.

[The glossary](GLOSSARY.md) defines project terms, including the distinction
between packaging checks and live verification.

## Releases and generated artifacts

Changesets own version updates. When a release change reaches `main`, the
release workflow opens or updates a **Version Packages** PR. That generated PR
updates `package.json` and `CHANGELOG.md`, then keeps the Claude Code and Codex
plugin manifest versions in lockstep. Merging it tags the release and adds its
changelog entry to the
[Releases page](https://github.com/v1-io/v1tamins/releases). The workflow also
runs the `validate` check on that PR's latest commit and shows the result there.
GitHub lists another run that waits for approval, which you can ignore. The
package is private to npm tooling; the workflow does not publish it to a package
registry.

Local runtime artifacts under `.v1tamins/` remain ignored. Keep raw
transcripts and credentials out of contributions.

Generated README images have an adjacent `.imagegen.md` record. Update the
image, its README use, and the generation record together.

## Requirements

- [Claude Code](https://claude.ai/code) and/or [Codex](https://openai.com/codex/)
- Node.js and npm for changesets and CI parity
- Python 3.9 or later for the checks, and for skills that include a Python helper
- `jq` for syncing versions at release

## License

[MIT](LICENSE) © 2026 v1tamins contributors.
