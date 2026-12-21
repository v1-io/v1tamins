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
[Codex](https://openai.com/codex/). It packages 42 focused skills for planning,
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

Name a skill directly when you want a specific workflow.

In Claude Code:

```text
/v1-debug trace why this test fails only in CI
/v1-deep-review review this branch for merge risk and maintainability
/v1-pr-description draft a visual summary and evidence for this pull request
/v1-land-pr open a draft pull request for this branch
/v1-figure-it-out check whether CSV exports include archived records and draft a reply
/v1-skin-suit use a natural, plainspoken style for this conversation
/v1-catch-up catch me up on what changed
/v1-what-next what should we work on next
/v1-menu help me choose a skill
```

In Codex:

```text
$v1-debug trace why this test fails only in CI
$v1-deep-review review this branch for merge risk and maintainability
$v1-pr-description draft a visual summary and evidence for this pull request
$v1-land-pr open a draft pull request for this branch
$v1-figure-it-out check whether CSV exports include archived records and draft a reply
$v1-skin-suit write a casual update from these notes
$v1-catch-up what changed since my last message
$v1-what-next where were we and what is next
$v1-menu help me choose a skill
```

You can also describe the job in plain language. Skills marked for implicit use
can be selected by the runtime from their compact metadata. High-impact and
deliberate workflows stay explicit or stop at a separate action gate.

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

The important parts are:

1. **One canonical skill source.** Every distributed skill lives under
   `plugins/v1tamins/skills/v1-<name>/`. Claude Code and Codex do not maintain
   separate copies.
2. **Compact routing metadata.** A runtime often chooses a skill before it
   loads the full `SKILL.md`. The skill description therefore states the core
   purpose and natural trigger phrases, while methods and edge cases stay in
   the body or references.
3. **An explicit invocation posture.** Each skill declares `implicit`,
   `selective_implicit`, or `explicit_only` in `agents/openai.yaml`.
4. **Focused live verification.** Fresh runtime checks observe discovery,
   selection, resource loading, and affected behavior. Keep unobserved host
   behavior separate from static packaging results.
5. **Static delivery checks.** The validator checks manifests, metadata,
   menu coverage, links throughout skill Markdown, version parity, and distribution
   boundaries before a change ships.

## Find the right skill

These common entry points cover much of the day-to-day work:

| You need to… | Start with |
| --- | --- |
| See what changed in this session and what needs your attention | [`/v1-catch-up`](plugins/v1tamins/skills/v1-catch-up/SKILL.md) |
| Decide what to work on next from the thread or the project's backlog | [`/v1-what-next`](plugins/v1tamins/skills/v1-what-next/SKILL.md) |
| Investigate an ambiguous request and prepare a reply or next move | [`/v1-figure-it-out`](plugins/v1tamins/skills/v1-figure-it-out/SKILL.md) |
| Turn a fuzzy request into clear requirements | [`/v1-interview-me`](plugins/v1tamins/skills/v1-interview-me/SKILL.md) |
| Cut an oversized plan, diff, PR, skill, prompt, or architecture to the smallest useful scope | [`/v1-bare-bones`](plugins/v1tamins/skills/v1-bare-bones/SKILL.md) |
| Debug an observable failure to a tested cause | [`/v1-debug`](plugins/v1tamins/skills/v1-debug/SKILL.md) |
| Repair a failing test suite | [`/v1-fix-tests`](plugins/v1tamins/skills/v1-fix-tests/SKILL.md) |
| Improve working but rough code | [`/v1-refine`](plugins/v1tamins/skills/v1-refine/SKILL.md) |
| Review a branch or PR before merge | [`/v1-deep-review`](plugins/v1tamins/skills/v1-deep-review/SKILL.md) |
| Open a PR or take it through CI to review readiness | [`/v1-land-pr`](plugins/v1tamins/skills/v1-land-pr/SKILL.md) |
| Write a PR title and visual summary | [`/v1-pr-description`](plugins/v1tamins/skills/v1-pr-description/SKILL.md) |
| Record UI evidence for a PR | [`/v1-prove-work`](plugins/v1tamins/skills/v1-prove-work/SKILL.md) |
| Design, restyle, or critique a UI, page, slide, or diagram | [`/v1-taste-buds`](plugins/v1tamins/skills/v1-taste-buds/SKILL.md) |
| Build a standalone interactive walkthrough | [`/v1-html-it`](plugins/v1tamins/skills/v1-html-it/SKILL.md) |
| Explain a concept or PR through narrated animation | [`/v1-explainer-video`](plugins/v1tamins/skills/v1-explainer-video/SKILL.md) |
| Write naturally from notes or improve an existing draft | [`/v1-skin-suit`](plugins/v1tamins/skills/v1-skin-suit/SKILL.md) |
| Research a complex question | [`/v1-deep-research`](plugins/v1tamins/skills/v1-deep-research/SKILL.md) |
| Create or audit an Agent Skill | [`/v1-skilling-it`](plugins/v1tamins/skills/v1-skilling-it/SKILL.md) |
| Design or review a skill plugin's architecture and shared contracts | [`/v1-bigxtha-plugin`](plugins/v1tamins/skills/v1-bigxtha-plugin/SKILL.md) |

### Workflows that compose

| Journey | Suggested chain |
| --- | --- |
| Idea to reviewed plan | `/v1-interview-me` → `/v1-strategy-review` → `/v1-bare-bones` → `/v1-prd` |
| Bug to verified fix | `/v1-debug` → `/v1-write-tests` → `/v1-refine` → `/v1-deep-review` |
| Planned unit to mergeable PR | `/v1-implement-unit` (includes review and landing phases) |
| PR review hand-off | `/v1-deep-review` → `/v1-address-review` → `/v1-land-pr` |
| Learning loop | `/v1-goldpan` (includes compounding) → `/v1-docs-freshness` |

These are useful paths, not a required framework. Start with the smallest skill
that matches the job.

## Complete skill catalog

<details>
<summary><strong>Plan and align</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-catch-up`](plugins/v1tamins/skills/v1-catch-up/SKILL.md) | You want a short visual recap of session outcomes and decisions that need you. |
| [`/v1-what-next`](plugins/v1tamins/skills/v1-what-next/SKILL.md) | The thread has paused and needs a clear next move, batched run, or cold-handoff brief. |
| [`/v1-interview-me`](plugins/v1tamins/skills/v1-interview-me/SKILL.md) | An idea, ticket, or feature request needs structured questions before implementation. |
| [`/v1-strategy-review`](plugins/v1tamins/skills/v1-strategy-review/SKILL.md) | A plan, PRD, or direction needs a strategic challenge. |
| [`/v1-bare-bones`](plugins/v1tamins/skills/v1-bare-bones/SKILL.md) | A plan, diff, PR, skill, prompt, or architecture needs stripping to its smallest useful scope. |
| [`/v1-shared-language`](plugins/v1tamins/skills/v1-shared-language/SKILL.md) | A team or codebase needs one clear domain vocabulary. |
| [`/v1-prd`](plugins/v1tamins/skills/v1-prd/SKILL.md) | A feature request needs a product requirements document. |
| [`/v1-learning-from-customers`](plugins/v1tamins/skills/v1-learning-from-customers/SKILL.md) | Customer discovery needs planning, audit, or synthesis. |
| [`/v1-testing-prototypes`](plugins/v1tamins/skills/v1-testing-prototypes/SKILL.md) | Prototype sessions need a test plan or evidence synthesis. |
| [`/v1-reviewing-usability`](plugins/v1tamins/skills/v1-reviewing-usability/SKILL.md) | A UI or flow needs a usability review. |

</details>

<details>
<summary><strong>Build and debug</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-implement-unit`](plugins/v1tamins/skills/v1-implement-unit/SKILL.md) | One adequately planned unit needs implementation, review, and PR hand-off. |
| [`/v1-debug`](plugins/v1tamins/skills/v1-debug/SKILL.md) | An observable problem needs a tested causal explanation. |
| [`/v1-fix-tests`](plugins/v1tamins/skills/v1-fix-tests/SKILL.md) | A failing test suite needs systematic repair. |
| [`/v1-write-tests`](plugins/v1tamins/skills/v1-write-tests/SKILL.md) | New or changed behavior needs focused unit tests. |
| [`/v1-e2e-testing`](plugins/v1tamins/skills/v1-e2e-testing/SKILL.md) | Browser end-to-end tests need implementation or debugging. |
| [`/v1-taste-buds`](plugins/v1tamins/skills/v1-taste-buds/SKILL.md) | A UI, page, component, slide, or diagram needs designing, restyling, or a visual critique, with variants to pick from when the look is open. |

</details>

<details>
<summary><strong>Review and improve</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-refine`](plugins/v1tamins/skills/v1-refine/SKILL.md) | Working code needs a quality pass, deslop, or hindsight rewrite. |
| [`/v1-deep-review`](plugins/v1tamins/skills/v1-deep-review/SKILL.md) | A PR or branch needs review for merge risk and maintainability. |
| [`/v1-review-board`](plugins/v1tamins/skills/v1-review-board/SKILL.md) | A PR needs a parallel, read-only multi-agent review and one finding ledger. |
| [`/v1-reviewing-data-graphics`](plugins/v1tamins/skills/v1-reviewing-data-graphics/SKILL.md) | Charts, dashboards, or metrics need an integrity and clarity review. |
| [`/v1-diagnosing-constraints`](plugins/v1tamins/skills/v1-diagnosing-constraints/SKILL.md) | A queue, process, or team needs its throughput constraint identified. |
| [`/v1-designing-habit-systems`](plugins/v1tamins/skills/v1-designing-habit-systems/SKILL.md) | A habit, routine, or cadence needs design or diagnosis. |

</details>

<details>
<summary><strong>Ship</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-pr-description`](plugins/v1tamins/skills/v1-pr-description/SKILL.md) | A PR needs a title and visual-first body with evidence and merge danger. |
| [`/v1-land-pr`](plugins/v1tamins/skills/v1-land-pr/SKILL.md) | A branch needs commit, push, and PR creation or CI and review follow-through. |
| [`/v1-address-review`](plugins/v1tamins/skills/v1-address-review/SKILL.md) | Existing PR review threads need resolution. |
| [`/v1-prove-work`](plugins/v1tamins/skills/v1-prove-work/SKILL.md) | Browser behavior needs a GIF as review evidence, with explicit confirmation before capture. |

</details>

<details>
<summary><strong>Research, communicate, and compound</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-figure-it-out`](plugins/v1tamins/skills/v1-figure-it-out/SKILL.md) | An ambiguous request or claim needs verified facts and a ready reply or next move. |
| [`/v1-deep-research`](plugins/v1tamins/skills/v1-deep-research/SKILL.md) | A complex question needs iterative multi-source research. |
| [`/v1-autoresearch-skill`](plugins/v1tamins/skills/v1-autoresearch-skill/SKILL.md) | A measurable target needs an autonomous optimization loop. |
| [`/v1-canon2skill`](plugins/v1tamins/skills/v1-canon2skill/SKILL.md) | Source material needs reusable skill ideas. |
| [`/v1-skin-suit`](plugins/v1tamins/skills/v1-skin-suit/SKILL.md) | Draft from scratch, rewrite stiff prose, or set a natural writing style for a task. |
| [`/v1-stickify`](plugins/v1tamins/skills/v1-stickify/SKILL.md) | Communication needs to be clearer and more memorable. |
| [`/v1-md2docs`](plugins/v1tamins/skills/v1-md2docs/SKILL.md) | Markdown needs publishing as a formatted Google Doc. |
| [`/v1-html-it`](plugins/v1tamins/skills/v1-html-it/SKILL.md) | A review, report, prototype, or explainer needs a self-contained HTML artifact. |
| [`/v1-explainer-video`](plugins/v1tamins/skills/v1-explainer-video/SKILL.md) | A concept, process, or PR benefits from a narrated animated explanation. |
| [`/v1-goldpan`](plugins/v1tamins/skills/v1-goldpan/SKILL.md) | Recent work needs scanning for lessons worth documenting. |
| [`/v1-docs-freshness`](plugins/v1tamins/skills/v1-docs-freshness/SKILL.md) | Existing documentation needs synchronization with shipped behavior. |

</details>

<details>
<summary><strong>Skills for skills and agents</strong></summary>

| Skill | Use it when |
| --- | --- |
| [`/v1-menu`](plugins/v1tamins/skills/v1-menu/SKILL.md) | You need the explicit index and help choosing a skill. |
| [`/v1-phone-a-friend`](plugins/v1tamins/skills/v1-phone-a-friend/SKILL.md) | Work needs an independent model or runtime opinion. |
| [`/v1-skilling-it`](plugins/v1tamins/skills/v1-skilling-it/SKILL.md) | An Agent Skill needs creation, editing, audit, validation, or a Canonical Source decision. |
| [`/v1-bigxtha-plugin`](plugins/v1tamins/skills/v1-bigxtha-plugin/SKILL.md) | A skill plugin needs capability boundaries, shared-resource ownership, handoff review, or cross-skill change analysis. |
| [`/v1-prompt-engineering`](plugins/v1tamins/skills/v1-prompt-engineering/SKILL.md) | A prompt, system prompt, hook, or sub-agent brief needs improvement. |

</details>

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
`/v1-implement-unit`, `/v1-review-board`, and `/v1-land-pr` stay
explicit even when their child skills are available for implicit use.

Some skills can push Git changes, publish documents, launch peer agents, record
browser proof, or update external systems. Their metadata records those side
effects, but metadata does not replace user approval or host permissions. Read
the selected skill before allowing a consequential action.

> [!WARNING]
> `/v1-land-pr` can keep a new pull request in draft while it runs CI and
> review hand-off, then mark it ready for review. It does not merge the PR or
> update an external tracker unless the repository has a configured tracker and
> the user explicitly requests that hand-off.

## Recommended companion: compound-engineering

Some workflows can compose with [Every's compound-engineering
plugin](https://github.com/EveryInc/compound-engineering-plugin):

- `/v1-goldpan` depends on its session readers and `/ce-compound` writer.
- `/v1-implement-unit` uses `/ce-work` when available and has a local fallback
  when it is not.

The packaged [companion guide](plugins/v1tamins/skills/v1-goldpan/references/companion.md)
owns installation instructions and missing-dependency behavior. Installation is
a separate action; source authoring or an audit does not install a companion.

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
2. Edit the Canonical Source under `plugins/v1tamins/skills/v1-<name>/`.
3. Keep the `SKILL.md` `name` aligned with its directory and add the required
   `agents/openai.yaml` metadata. Declare `policy.invocation_posture` and set
   `interface.display_name`, `interface.short_description`, and `interface.default_prompt`.
   Keep the frontmatter description focused on
   the core purpose and distinct natural triggers; target 180 characters or
   fewer.
4. Update [`v1-menu`](plugins/v1tamins/skills/v1-menu/SKILL.md) when a skill
   is added, renamed, removed, or changes invocation posture. Keep the README
   skill count, catalog, and entry points aligned with the catalog.
5. Add a changeset with `npx changeset` for distributed package changes.
   Changesets owns package and manifest version updates.
6. Run the packaging check below. Verify changed skill behavior proportionately
   in a real project and run affected offline tests for executable changes.
7. Review the diff for privacy, portability, and broken references, then open
   a pull request.

The full authoring workflow is in
[`/v1-skilling-it`](plugins/v1tamins/skills/v1-skilling-it/SKILL.md).
Use [`/v1-bigxtha-plugin`](plugins/v1tamins/skills/v1-bigxtha-plugin/SKILL.md)
when the question spans plugin capabilities, shared resources, or handoffs.
It passes bounded skill edits to the authoring owner and retains responsibility
for the plugin result. GitHub
Issues are the public [issue tracker](docs/agents/issue-tracker.md).

## Validation

Install development dependencies once:

```bash
npm ci --no-audit --no-fund
```

Run the repository-native static check:

```bash
scripts/validate-plugin.sh --verbose
```

It checks marketplace and plugin manifests, package paths, skill frontmatter,
Codex metadata, invocation policies, menu coverage, bundled assets, local skill
links, portability, and version agreement. Local Markdown links are checked
from the containing file throughout each skill folder, including references;
required resources must stay inside the plugin after symlink resolution.
The check has no repository-root fallback. It does not parse every possible
Markdown form, call a model, or prove runtime reachability or behavior.

Offline tests cover invocation-policy and portability checks, plus shipped
helpers for peer discovery, process supervision, credential filtering, and
artifact conversion. Run the affected commands when changing those components:

```bash
ruby scripts/test-check-skill-metadata.rb
ruby scripts/test-check-skill-assets.rb
python3 scripts/test-check-shared-portability.py
python3 scripts/test-peer-contract.py
python3 scripts/test-peer-boundary.py
python3 scripts/test-peer-manifest-races.py
bash scripts/test-peer-run.sh
python3 scripts/test-pr-description.py
python3 scripts/test-address-review.py
python3 scripts/test-pr-review-ops.py
python3 scripts/test-artifact-converters.py
python3 scripts/test-with-server.py
python3 scripts/test-lint-skill.py
python3 scripts/test-skill-ops.py
python3 scripts/test-plugin-inventory.py
python3 scripts/test-resolve-skill-root.py
python3 scripts/test-ocr-pdf.py
```

CI runs packaging checks and offline tests in separate steps.

For changed plugin loading, invocation, routing, or skill behavior, use the
project-local [verify-v1tamins](.agents/skills/verify-v1tamins/SKILL.md) skill.
It guides a focused manual runtime check and keeps evidence under ignored
`.v1tamins/verify/`. It has no custom runner or mandatory eval fixtures.

[The glossary](GLOSSARY.md) defines project terms, including the distinction
between packaging checks and live verification.

## Releases and generated artifacts

Changesets own version updates. When a release change reaches `main`, the
release workflow opens or updates a **Version Packages** PR. That generated PR
updates `package.json` and `CHANGELOG.md`, then keeps the Claude Code and Codex
plugin manifest versions in lockstep. The package is private to npm tooling;
the workflow does not publish it to a package registry.

Local runtime artifacts under `.v1tamins/` remain ignored. Keep raw
transcripts and credentials out of contributions.

Generated README images have an adjacent `.imagegen.md` record. Update the
image, its README use, and the generation record together.

## Requirements

- [Claude Code](https://claude.ai/code) and/or [Codex](https://openai.com/codex/)
- Node.js and npm for changesets and CI parity
- Ruby for YAML and skill-frontmatter validation; no gems are required
- Python 3 for portability checks and helper tests
- `jq` for JSON manifest validation

## License

[MIT](LICENSE) © 2026 v1tamins contributors.
