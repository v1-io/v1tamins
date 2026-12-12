# Anthropic Host Adapter

Read this reference only when Claude Code, Claude.ai, or Anthropic's Skills API
is a target runtime or Deployment Target. Verify current official documentation
before changing a managed installation or uploading through an API.

## Classification and precedence

- **[Anthropic]** Rules here describe Anthropic surfaces, not universal Agent
  Skills requirements.
- **[Protocol]** Keep one portable `SKILL.md` core; add Anthropic-only fields
  or execution behavior conditionally rather than maintaining a second
  Claude-specific body.

## Claude Code locations and discovery

- **[Anthropic]** Choose location by audience: personal skills at
  `~/.claude/skills/<skill-name>/SKILL.md`, project skills at
  `.claude/skills/<skill-name>/SKILL.md`, plugin skills under
  `<plugin>/skills/<skill-name>/SKILL.md`, and enterprise skills through
  managed settings.
- **[Anthropic]** Project-local skills are supported for repo-specific
  workflows; keep always-loaded project facts in project instructions.
- **[Anthropic]** Claude Code discovers skills from parent and nested
  directories. Inspect the project and its local instructions before creating a
  duplicate or shadowed skill.
- **[General guidance]** Keep the selected editable directory as the Canonical
  Source; treat plugin installs, managed copies, and runtime-discovered copies
  as Deployment Targets unless the user assigns ownership there.

For plugins, check the [loading mode](https://code.claude.com/docs/en/plugins/loading)
and [manifest](https://code.claude.com/docs/en/plugins/manifest-reference).
A `--plugin-dir` check loads local work. A marketplace install can run a
versioned cache copy. Compare the observed paths and file contents in a new
session outside the source checkout before claiming installed behavior.

## Claude Code frontmatter and invocation

Allowed Anthropic frontmatter fields, types (boolean checks, `context` values),
unknown-field warnings, and cross-host posture conflicts with
`agents/openai.yaml` are enforced by [lint_skill.py](../scripts/lint_skill.py)
(`--host anthropic --json`; query `--describe-schema anthropic` for live field
definitions). Confirm current host docs before relying on a newer field.

Behavioral distinctions the linter cannot judge:

- **[Anthropic]** Put the key use case first in `description`, because Claude
  can drop less-used descriptions from a crowded listing while retaining
  names. Check discovery separately from what survives compaction.
- **[Anthropic]** Set `disable-model-invocation: true` for user-triggered
  workflows—especially side-effectful actions whose timing Claude must not
  choose. This also omits the description from model discovery.
- **[Anthropic]** Set `user-invocable: false` only for background knowledge
  that shouldn't appear as a slash command; it does not prevent Claude from
  invoking the skill.
- **[Anthropic]** Treat `allowed-tools` as pre-approval bounded by Claude
  Code's permission model. Use `disallowed-tools` for temporary restriction and
  permission settings for durable policy.
- **[Anthropic]** Use `context: fork` only for self-contained tasks that run
  without conversation history—never for passive guidelines with no actionable
  prompt. When specifying `agent`, verify its context and tools fit the task;
  some built-in agent types omit project context.
- **[Anthropic]** Verify current syntax before using argument or string
  substitutions. Treat command interpolation or shell-backed context as
  executable behavior and review its inputs, permissions, and failure modes.
- **[Anthropic]** Loaded skill content stays in the conversation and is not
  re-read on every turn. Re-read the Canonical Source explicitly before editing
  or resolving drift.

## Claude.ai, API, and managed deployment

- **[Anthropic]** Claude Code, Claude.ai, and API uploads are separate surfaces
  that don't automatically synchronize.
- **[Anthropic]** Treat API and managed workspace uploads as Deployment Targets
  derived from a durable source; don't maintain separate bodies. Use source
  control for history, review, and rollback across surfaces.
- **[Anthropic]** API requests support a bounded number of simultaneous skills;
  check the current documented limit and evaluate recall before consolidating
  or routing a larger catalog.
- **[Anthropic]** Pin reviewed versions for production deployment, preserve
  rollback provenance, and re-run evaluation and security review on updates.
- **[General guidance]** Upload, organization-wide deployment, replacement,
  rollback, and deletion are separate external mutations. Require authorization
  per action and report partial target results independently.

## Anthropic authoring and security guidance

- **[Anthropic]** Write specific, third-person descriptions with key terms.
  Keep time-sensitive claims out of the durable core or mark them for
  re-verification.
- **[Anthropic]** When behavior is testable, establish representative
  evaluation gaps and baselines before adding heavy guidance, calibrated to
  risk rather than required for low-risk or subjective edits.
- **[Anthropic]** Test on the intended deployment models and surfaces; don't
  claim cross-model or cross-surface behavior from one passing run.
- **[Anthropic]** Review network calls, credentials, broad filesystem access,
  path traversal, executable code, and instruction manipulation before
  enterprise deployment.

## Anthropic validation

- **[General guidance]** Run [lint_skill.py](../scripts/lint_skill.py)
  (`<skill-dir> --host anthropic --json`, or `--host all --json` when
  `agents/openai.yaml` is present) to check portable structure, Anthropic
  frontmatter types, and posture parity.
- **[Anthropic]** Separately verify runtime discovery, substitutions,
  permissions, fork behavior, and Claude.ai/API deployments; record deployed
  version or checksum when exposed.
- **[General guidance]** Report targets using the host-neutral action and
  verification fields in the Sources and Deployment reference loaded from
  `SKILL.md`—no Anthropic-only statuses. Map an unavailable surface to
  `action_status: blocked` and unverifiable read-back after a completed action
  to `verification_status: unknown`.

## Official sources

- [Extend Claude with skills](https://code.claude.com/docs/en/skills)
- [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- [Skills for enterprise](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/enterprise)
