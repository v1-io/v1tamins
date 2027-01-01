---
name: v1-skilling-it
description: Create, edit, audit, validate, or locate an Agent Skill, or find skill ideas in a source. Triggers on "create a skill", "audit this SKILL.md", or "where should this skill live?".
---
# Skilling It

Create and maintain Agent Skills. Keep the authoritative source separate from
the places runtimes consume them.

## Workflow

### 1. Classify the request

To find skill ideas in a book, article, course or set of notes, read
[skill ideas](references/skill-ideas.md), give your recommendations and stop.
The steps below start once the user picks an idea to build.

Otherwise, name the requested lifecycle stages: create, edit, audit, validate, package,
install, publish, or an explicit mix. Record the stopping point. For an audit, stay read-only and open
[evaluation and review](references/evaluation-and-review.md) before judging
the skill. Identify missing requirements without inventing business rules.
A sound workflow may need no edit. Don't treat an edit as permission to relocate, rename, install,
upload, publish, push, or replace a skill destructively.

### 2. Resolve ownership before paths

Follow a supplied Canonical Source. Read its local instructions and inspect the
entire existing skill folder before asking questions already answered there.

If ownership isn't settled, ask where the authoritative skill should live and
who should use it. Offer: personal/global, current project or nested package,
shared plugin/repository, durable managed source, or a custom location. Also
resolve target runtimes, requested Deployment Targets, and lifecycle stop as
independent contexts.

The Canonical Source needs a stable identity you can find later, and it must
stay readable and editable. Treat caches, generated installs, opaque uploads,
and copied packages as Deployment Targets. Read
[sources-and-deployment.md](references/sources-and-deployment.md) whenever you
resolve locations, permissions, deployment, where a copy came from, drift, or
an interface that can't persist the selected source.

Project-specific skills are fine. Put always-loaded facts in project
instructions only when there's no on-demand workflow, reusable reference, or
executable behavior worth packaging as a skill.

### 3. Discover concrete behavior

Capture concrete use cases, phrases that should and should not activate the
skill, expected outputs, edge cases, dependencies, permissions, and success
criteria you can check. For an existing skill, keep its name and location
unless the user explicitly approves a migration.

If a new skill's value is in doubt, apply the five tests in
[skill ideas](references/skill-ideas.md).

For reported failures, inspect available traces and the current source for
skipped actions, unread references, conflicting rules, and premature completion
before attributing the cause to length. Separate observations from hypotheses.

For a plugin change, identify affected callers and shared contracts. Return
the bounded edit and its checks to the plugin owner when working on its behalf.
Do not start a parent workflow. For repeated mechanical failures, apply
[code over prose](../v1-bigxtha-plugin/references/architecture.md#code-over-prose).
Check whether the agent had to write the format, found the supported tool,
and could use it. Repair the actual failure before adding machinery.

### 4. Resolve the name

Keep a supplied valid name. If a confirmed protocol or host rule rejects it,
name the exact constraint and offer corrected variants. Skip naming for edits
and audits.

For an unnamed creation, resolve the Canonical Source and target runtimes
first, then present exactly 10 numbered candidates in chat. Span at least
these four approaches: literal, metaphorical, playful compound, and
action-oriented. Give each candidate a human-facing title, a canonical slug
that names the capability, and a one-sentence rationale. Mark exactly one
recommendation. Accept a number, slug, or custom eleventh answer.

Don't scaffold or write any skill file until the user selects or supplies the
name. Use a native blocking-question tool when it can accept the reply;
otherwise ask in chat. Don't shrink the 10 candidates to fit a tool's option
limit.

### 5. Author the Canonical Source

After an explicit create request plus a resolved Canonical Source and name,
write the source immediately. Don't ask for a redundant preview approval. If
the interface can't persist that source, return a complete artifact or handoff
explicitly marked `unpersisted`.

Read [portable structure](references/agent-skills-protocol.md) before
authoring or validating format. Keep a single `SKILL.md`. Check the
[OpenAI adapter](references/host-openai.md) or
[Anthropic adapter](references/host-anthropic.md) for that host's metadata,
discovery, or deployment rules. Apply project policy separately. Before sharing
private lessons, read [public-safe extraction](references/public-safe-extraction.md).

Lead the description with the distinct task and natural triggers. Use imperative
steps. Keep mode, required inputs, allowed actions, stop rules, and observable
outputs in the entry point. Put gates before their actions. Link each needed
resource directly from the skill's entry point with a load condition. Move only substantial conditional
methods out. Preserve required outcomes when shortening instructions.

### 6. Use the intended tools and protect existing edits

Read [executable resources](references/executable-resources.md) before writing
or running helpers. Inspect third-party resources statically. Keep untrusted
code away from secrets, network, and broad filesystem access.

Use the [resolver](../../scripts/resolve-skill-root.sh) shipped with this
trusted guide, passing `v1-skilling-it` and the exact marker
`scripts/skill_ops.py` or `scripts/lint_skill.py` for each command.
Run the script under the returned directory against the selected target.
Stop that step if the package or marker cannot be verified. Never search
the target checkout or another cache for substitute tooling.

For scaffolding or paired metadata use [skill_ops.py](scripts/skill_ops.py).
Check `--describe-schema` for current inputs and write guarantees.

- Use `init` only for a new skill. Choose the host explicitly. Use `portable`
  for a standalone skill without a host adapter.
- For an update, run `inspect <skill-dir>` before preparing the edit. Copy its
  complete `digests` map into `expected_digests` on `upsert-metadata`. Include
  `SKILL.md` and `agents/openai.yaml`, retaining `null` for an absent adapter.
  Use the same pair for a dry run and apply. On conflict, reread both files,
  reconcile the change, and prepare a new request. Never refresh hashes blindly.
- Check the receipt and read back the result. The writer preserves body bytes,
  checks posture, and replaces files individually under an advisory lock.
  Handled failures can roll back. After interruption inspect both files.
  Before direct body edits, reread the source and reconcile any drift.

### 7. Validate and report

Run [lint_skill.py](scripts/lint_skill.py) with
`<skill-dir> --host <portable|anthropic|openai|all> --json`. Inspect
`--describe-schema [scope]` for coverage. Resolve errors before advancing,
or report them without editing in audit mode. Run the owner's packaging,
privacy, dependency, and executable checks where applicable.

Use [evaluation and review](references/evaluation-and-review.md) for behavior.
Separate named invocation from natural selection, then check actual reference
reads, decisions, outputs, and effects. A successful helper covers its own
operation. Report missing work and behavior as pass, fail, or inconclusive
for the host and exact copy tested.

Stop at the authorized stage. Use [source and target results](references/sources-and-deployment.md)
to report each action and verification independently. Mark unverified targets
`unknown` with the reason. Do not collapse partial results into one success.
