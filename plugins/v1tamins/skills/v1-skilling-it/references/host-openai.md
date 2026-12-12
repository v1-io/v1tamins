# OpenAI Host Adapter

Read this reference only when OpenAI Codex, ChatGPT, the OpenAI API, or an
OpenAI plugin is a target runtime or Deployment Target. Verify current official
documentation before an upload, installation, publication, or workspace change.

## Classification and precedence

- **[OpenAI]** Rules here describe OpenAI surfaces and don't apply to other
  Agent Skills clients.
- **[Protocol]** Keep the one canonical `SKILL.md` compliant with the Agent
  Skills spec; add OpenAI metadata beside it instead of forking the body.

## OpenAI skills and deployment surfaces

- **[OpenAI]** OpenAI Skills follow the Agent Skills standard across ChatGPT,
  Codex, and the API, subject to product and workspace support.
- **[OpenAI]** Treat ChatGPT creation, upload, install, share, and workspace
  publication as distinct lifecycle actions—authoring a source does not install
  or share it.
- **[OpenAI]** Treat Personal Skills added on ChatGPT desktop separately from
  web or mobile; those installations don't automatically synchronize.
- **[OpenAI]** Treat a ChatGPT upload or workspace copy as a Deployment Target,
  not the Canonical Source, unless the user explicitly selects a durable
  managed source they can still find, read, and edit.
- **[OpenAI]** Plugins can package skills alongside apps or app templates; app
  permissions, role access, action controls, approvals, and source-system
  permissions still govern app-backed behavior.
- **[OpenAI]** Visibility does not guarantee installability or invocability;
  plan, region, role, surface, workspace policy, and app availability may block
  a skill or plugin.
- **[OpenAI]** Ask separately before upload, install, share, workspace or
  plugin publication, or app-backed writes unless already authorized for that
  exact stage.

## Codex metadata

[Codex skills](https://developers.openai.com/codex/skills) can use optional
`agents/openai.yaml` UI and policy metadata. Setting
`policy.allow_implicit_invocation: false` still permits explicit invocation.
A crowded catalog can shorten descriptions and then omit entries. Check what
the model actually saw before rewriting a trigger.

**v1tamins convention.** The repository requires an adapter. Its
`invocation_posture` and `side_effects` describe project policy. The
[local linter](../scripts/lint_skill.py) checks the full UI trio when the
project posture is present. The [metadata writer](../scripts/skill_ops.py)
synchronizes that posture with the Claude control. A host-only policy can
stand alone. Keep packaging and live checks separate.

**Distribution.** For new plugins check the [OpenAI manifest rules](https://developers.openai.com/plugins/build/plugins).
Root `plugin.json` can carry `extensions.com.openai`. That object replaces
the entire OpenAI overlay. Existing `.codex-plugin/plugin.json` remains
supported. Check which manifest supplies each setting before changing layout.
For [public submission](https://developers.openai.com/plugins/deploy/submission-errors)
the accepted skill policy keys are `products` and `allow_implicit_invocation`.
Check the actual submission artifact independently. Preserve the owner's
source policy and stop to resolve any conflict before submitting.

Judgment rules:

- **[OpenAI]** Put UI-facing metadata in `agents/openai.yaml` when the Codex
  packaging convention uses it; never move portable instructions out of
  `SKILL.md` just to populate it. Keep `display_name`, `short_description`, and
  `default_prompt` faithful to the finished skill's capability and triggers.
- **[OpenAI]** Include optional visual fields only when the user or owning
  package supplies them; don't invent brand assets or colors.
- **[OpenAI]** Treat invocation policy and UI metadata as runtime behavior
  requiring routing/behavior verification, not passive documentation.
- **[General guidance]** Inspect installed OpenAI tooling and repo conventions
  before choosing a generator or validator; bundled helper paths are not
  portable protocol requirements.

## ChatGPT and workspace safety

- **[OpenAI]** Review an uploaded skill and its source even when ChatGPT's scan
  passes; treat external instructions, supporting files, and code as untrusted
  input until reviewed.
- **[OpenAI]** Preserve least privilege for app-backed plugins: start read-only
  where possible, enable only required actions, constrain workspace data
  sources, and respect source-system access.
- **[OpenAI]** Stop and report administrator, role, authentication, or policy
  blockers instead of weakening access boundaries or claiming deployment.

## Material bundled `skill-creator` guidance

The bundled OpenAI `skill-creator` is first-party host guidance, not an Agent
Skills protocol extension. Apply this conflict classification:

| Guidance | Classification | Disposition | Rule |
|---|---|---|---|
| Concise body, progressive disclosure, deliberate degrees of freedom | General guidance | Adopted | Apply across skills; aligns with protocol. |
| Capture examples, plan resources, validate, iterate on real usage | General guidance | Adopted | Default sequence; skip a step only with a stated reason. |
| Scripts for deterministic work, references for detail, assets for outputs | General guidance | Adopted | Create only resources required by concrete use cases. |
| Directly discoverable resources, no duplicated material | General guidance | Adopted | Link every required resource from `SKILL.md` with a load condition. |
| Generate `agents/openai.yaml` with OpenAI helpers | OpenAI | Host-scoped | Apply only when the OpenAI host or Canonical Source uses that schema. |
| Default new skills to `$CODEX_HOME/skills` or `~/.codex/skills` | OpenAI | Superseded | Resolve Canonical Source ownership first; use Codex path only if chosen. |
| Always use bundled `init_skill.py` and `quick_validate.py` | OpenAI | Host-scoped | Use only when present and matching the owner; else use native tooling (or bundled `skill_ops.py` and `lint_skill.py`). |
| Permit only `name` and `description` in frontmatter | OpenAI | Rejected as universal | Protocol allows optional `license`, `compatibility`, `metadata`, `allowed-tools`; repos may constrain locally. |
| Prefer short verb-led names | General guidance | Adopted as preference | Keep valid user-supplied names; not a protocol constraint. |
| Forward-test with fresh agents without leaking answers | General guidance | Adopted | Calibrate runs to risk; don't require subagents when unavailable/unsafe. |
| Omit README, install guide, quick reference, changelog per skill | General guidance | Adopted | Exclude auxiliary files unless the package or user requires them. |

## OpenAI validation

- **[General guidance]** Run [lint_skill.py](../scripts/lint_skill.py)
  (`<skill-dir> --host openai --json`, or `--host all --json` for cross-host
  posture parity) to check `SKILL.md` and `agents/openai.yaml`.
- **[OpenAI]** Separately verify invocation behavior, discovery, and the actual
  requested OpenAI deployment.
- **[General guidance]** Record the Canonical Source path/identifier and digest
  or revision, then report every ChatGPT, Codex, API, or plugin target using
  the host-neutral fields in the Sources and Deployment reference loaded from
  `SKILL.md`—no OpenAI-only statuses. A completed upload without target
  read-back is `action_status: succeeded` and `verification_status: unknown`;
  never report missing evidence as `verified`.

## Official sources

- [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
- [Plugins in ChatGPT and Codex](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt-and-codex)
