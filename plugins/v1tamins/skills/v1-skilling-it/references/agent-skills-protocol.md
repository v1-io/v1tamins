# Agent Skills Protocol

Read this reference whenever creating, editing, or validating a portable Agent
Skill. It defines the common floor. Host adapters may add behavior for their
own runtime, but they don't rewrite this protocol.

## Classification and precedence

- **[Protocol]** Rules come from the
  [Agent Skills specification](https://agentskills.io/specification). Apply
  protocol requirements before host extensions.
- **[General guidance]** Authoring recommendations rather than format
  requirements. When sources conflict, keep the portable protocol in the shared
  `SKILL.md` and put host-specific behavior only in that host's adapter.

## Required portable shape

Use [lint_skill.py](../scripts/lint_skill.py) with `--host portable --json` for
the supported frontmatter checks and package path safeguards. Inspect
`--describe-schema portable` for limits. The linter's parser, containment
policy, and warnings are implementation choices. A target can impose more
rules. Use [skill_ops.py](../scripts/skill_ops.py) for supported writes.

Judgment rules the linter cannot check:

- **[Protocol]** Write `description` to state both what the skill does and when
  an agent should activate it, including task-relevant keywords.
- **[Protocol]** Use optional `compatibility` only for environment requirements.
  The experimental `allowed-tools` field uses a space-separated string. A
  YAML list is a host extension. Check actual tool permissions separately.
- **[Protocol]** Choose reasonably unique keys in `metadata` so entries don't
  collide across tools.

Minimal portable example:

```markdown
---
name: release-note-review
description: Reviews release notes for omissions, ambiguity, and upgrade risk. Use when drafting or auditing product release notes.
---

# Release Note Review

Compare the draft against the shipped changes. Report each missing or ambiguous
item with its impact and a proposed correction.
```

## Optional resources

- **[Protocol]** Put executable code in `scripts/`, on-demand docs in
  `references/`, and static output files in `assets/` only when needed. Keep
  scripts self-contained or document dependencies, return helpful errors, and
  handle known edge cases.
- **[General guidance]** Create a resource only for a concrete use case; never
  scaffold empty directories or placeholders. Add a script for deterministic or
  repeatedly rewritten code, a reference for detailed task knowledge, and an
  asset for static output inputs. Keep one source of truth—don't duplicate
  details between `SKILL.md` and a reference.

## Progressive disclosure and file references

[lint_skill.py](../scripts/lint_skill.py) checks package-relative links, rejects
`file:` URIs and escaping paths/symlinks, warns on multi-hop reference chains,
and emits an advisory warning above 500 body lines.

Authoring judgments:

- **[General guidance]** Design for discovery by name and description, then
  body activation and on-demand resources. Verify what the host really lists.
  [Description guidance](https://agentskills.io/skill-creation/optimizing-descriptions)
  favors imperative triggers. Other hosts recommend third person. Test the
  wording on natural tasks and near misses.
- **[General guidance]** The spec's ~5,000-token / 500-line body targets are
  authoring guidance, not format validity limits or proven reliability
  thresholds. Choose disclosure from workflow needs; don't shorten away
  required behavior.
- **[General guidance]** Link every required resource directly from `SKILL.md`
  with its load condition, placed before the action it governs—an unread
  reference cannot govern execution. Add a compact table of contents when a
  long reference would hide its scope during preview.

## Authoring contract

- **[General guidance]** Before drafting, capture concrete use cases, positive
  and negative triggers, expected outputs, edge cases, dependencies,
  permissions, and checkable success criteria.
- **[General guidance]** Keep one portable `SKILL.md` across runtimes; add only
  conditional host metadata rather than parallel runtime-specific bodies.
- **[General guidance]** Match specificity to risk: flexible prose when several
  approaches work, a parameterized procedure when one pattern is preferred, and
  exact commands or scripts when a wrong sequence is costly.
- **[General guidance]** Use an exact template only when downstream steps
  depend on that shape as a contract; label adaptable formats as defaults.
  Prefer concrete input/output examples, including at least one boundary or
  failure example when a happy path could conceal unsafe behavior.
- **[General guidance]** For branching workflows, name the decision and entry
  condition first; move large branches to directly linked references.
- **[General guidance]** For quality-critical work, define a feedback loop with
  an artifact, an observable check, a correction step, and a stop condition—not
  an unchecked "validate and improve" step.
- **[General guidance]** Keep an instruction only when it changes a trigger,
  gate, artifact, command, threshold, example, failure mode, or stop rule.
- **[General guidance]** Use a project-local skill for on-demand workflows or
  references; keep always-loaded project facts in project instruction files.

## Validation

- **[General guidance]** Run [lint_skill.py](../scripts/lint_skill.py)
  (`<skill-dir> --host portable --json`) for format and link containment.
  Use `skills-ref validate` as a separate format check where available.
- **[General guidance]** Also validate the selected host adapter, local repo
  rules, executable resources, privacy, routing, and representative behavior
  before claiming completion. Report the editable Canonical Source separately
  from derived Deployment Targets, and re-read the Canonical Source before
  editing rather than editing a cache or opaque upload.

## Conditional v1tamins house rules

Apply only when `plugins/v1tamins/skills/` is the selected Canonical Source
(repository rules, not universal Agent Skills requirements):

- **[v1tamins]** Prefix the skill directory and frontmatter `name` with `v1-`.
  Aim for a description of 180 characters or fewer in this repository.
- **[v1tamins]** Add `agents/openai.yaml` matching the repo's metadata and
  invocation-policy schema; keep one shared `SKILL.md` across both manifests
  with no per-skill settings file or second body.
- **[v1tamins]** Verify invocation and routing behavior proportionately when
  description, posture, OpenAI metadata, or routing guidance changes.
- **[v1tamins]** Update the README catalog whenever a skill is added, renamed,
  removed, or changes invocation posture.
- **[v1tamins]** Add a Changeset for distributable changes; don't hand-edit
  package/plugin versions or `CHANGELOG.md`.
- **[v1tamins]** Run `scripts/validate-plugin.py --verbose` and the repo's
  privacy/portability scan before completion.

## Source

- [Agent Skills specification](https://agentskills.io/specification)
