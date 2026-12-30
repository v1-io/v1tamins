---
name: v1-interview-me
description: Interview to flesh out an idea, spec a feature, or align before editing, implementing, or dispatching workers. Triggers on "interview me", "help me spec this", or "align before".
allowed-tools:
  - Bash
  - Read
  - Grep
  - Glob
  - AskUserQuestion
  - Skill
---
# Interview Me

Interview to clarify an idea or settle decisions before work starts. Ask for judgment, intent, and domain knowledge. Look up the rest.

## Usage

Typical invocations:
- Claude Code: `/v1-interview-me [TICKET_ID or idea]`
- Codex: invoke `v1-interview-me` from the skills menu or use `$v1-interview-me [TICKET_ID or idea]`

```text
/v1-interview-me
/v1-interview-me <TICKET_ID>
/v1-interview-me <paste idea or feature description>
```

Conversational triggers include "I have an idea for X", "help me spec out Y", "flesh out this concept", "interview me before kicking off workers", and "align on everything before you edit".

## Before the interview

**Understand the starting point.** Read any provided context and identify what's stated vs. assumed, the domain, and the stakeholders.

**Gather context first — explore, don't ask.** If a question can be answered by reading the codebase, the issue tracker, or existing docs, explore instead of asking. Only interview for what requires the user's judgment, intent, or domain knowledge.

## When another skill calls

Another skill, such as `v1-explainer-video`, can run this interview for its own choices. The caller supplies the known context, the choices to resolve with a recommended answer for each, and any skip option. Skip posture classification, with-docs mode, completion, output format, and next steps. Run the [interview loop](references/interview-loop.md) on the caller's choices only, offer the skip option in every round, and stop when every caller choice is closed or the user picks the skip option. Return each choice as decided, deferred, or blocked. The caller owns the rest of the workflow.

## Choose the interview posture

Classify the session before asking the first question:

| Posture | Use When | Interview Bias |
|---------|----------|----------------|
| **Pre-flight alignment** | The task is known and the user wants to align quickly before implementation, editing, or dispatching parallel workers or subagents | One batch of consequential decisions, then an Alignment Contract ready for execution |
| **Startup diagnostic** | Customer, revenue, fundraising, market, internal sponsor, adoption, or "worth building" language appears | Name the decision to inform, then look for real demand: the last time the problem happened, the current workaround and its cost, and any money or commitment. Compliments and "I would use it" are not evidence |
| **Builder exploration** | Side project, learning, hackathon, open source, creative tool, or "cool thing" language appears | Delight, fastest demo, who to show, surprising combinations, next build step |
| **Implementation spec** | The user wants a full spec, or the build still has unresolved design or requirements that need deeper discovery | Decisions, constraints, edge cases, integration, validation |
| **Socratic operational diagnostic** | Bottleneck, queue, WIP, throughput, "everything is urgent", process failure, handoff delay, or stuck team language appears | Name the system's goal, then find the one step that limits output: where work waits and what sits idle after it. Protect that step before adding capacity |

Default to **Pre-flight alignment** when the task is known and the user asks to align before starting. Use the deeper postures when the problem, goal, or design still needs discovery or the user asks for a full spec.

Default to **Startup diagnostic** when the user asks whether something is worth building. Default to **Builder exploration** when the user wants to riff before committing. Switch postures mid-interview if the user's answers reveal a different job.

**Builder exploration prompts:**
- What's the version you would be excited to show someone this week?
- What would make the first demo feel surprisingly good?
- What's the fastest path to something usable?
- What existing thing is closest, and what should be different?
- What would the 10x version include if time were free?

End every posture with one concrete assignment: the next thing the user or agent should do.

## Run pre-flight alignment

Follow [the pre-flight loop](references/interview-loop.md#pre-flight-alignment).
Read the relevant files, project guidance, and Git state first. Ask only about
the 3–6 open decisions most likely to cause rework, a wrong tradeoff, or a
surprise. Treat stated requirements as settled. Use fewer when fewer qualify.

Ask in one numbered batch. Give each decision a plain-English label that says
what would change, lettered choices, a concrete `(Recommended)` default, and
its tradeoff. Accept a single reply such as `1A, 2B, default rest — go`.

Once the decisions are settled, emit a compact **Alignment Contract** with
settled decisions, explicit non-goals, and stop boundaries. Hand it to the
authorized implementation or dispatch workflow, which owns implementation
edits and worker launches. The contract replaces the deeper loop's checkpoints,
completion checks, and output formats.

## Run the deeper interview loop

For discovery postures, run the loop in [interview-loop.md](references/interview-loop.md): map the decision tree, open with the right first question, calibrate depth, and conduct the interview one focused round at a time. Two mechanics that define the loop:

- **Every question carries a recommended answer** — the first AskUserQuestion option is your proposed answer, labeled `(Recommended)`, so the user reacts to a concrete proposal. This is the default questioning shape, not an occasional flourish.
- **Close every decision** (decided / deferred / blocked) before moving on, and share a progressive-synthesis checkpoint every 2-3 rounds.

The loop also holds uncertainty handling, the question-category tables, constructive-challenge and pivot guidance, and the specification template.

## With-docs mode: make the interview compound

With-docs is **opt-in** — the default interview is a pure conversation that writes nothing. Enable it only when the user asks (e.g. "keep a glossary as we go") or accepts it when offered. When interviewing inside a repo, offer it once in the opening round as a recommended-answer question — "Keep a running glossary and record hard-to-reverse decisions as we go? **(Recommended)**" — and enable writes only if they accept. Never write to the repo on mere repo-detection. Once enabled, write results as they land so the next session doesn't re-explain the same facts:

**Resolved terms → the glossary, inline.** The moment a domain term is settled
(not merely raised), add or update that one entry in the glossary. Use the path
the user or project instructions name, otherwise an existing `GLOSSARY.md` or
`LANGUAGE.md`. If several exist with no clear owner, ask which governs. Create
`LANGUAGE.md` only when there is none.

- Follow the file's existing format. In a new file, use a table of term,
  one-sentence definition, and aliases to avoid.
- Define what the term is, in the words a domain expert would use. When several
  words compete, pick one and list the rest as aliases to avoid.
- Skip general programming terms and names of modules or classes.
- Match on the canonical name and leave every other entry untouched.

Write as terms land, not in a batch at the end.

**Hard-to-reverse decisions → an ADR, gated.** Offer to record a decision as an ADR only when it clears all three gates:
- **Hard to reverse** — undoing it later is expensive (data shape, public contract, framework choice).
- **Surprising without context** — a competent reader would ask "why this way?" without the rationale.
- **A real trade-off** — a genuine alternative was given up, not a foregone choice.

A session that produces zero ADRs is normal — most decisions don't clear the gate. When one does, write it to the project's ADR directory if it has one (`docs/adr/`, `docs/decisions/`, or `adr/`); if more than one exists, prefer the directory that already holds ADRs, and ask once if it's still ambiguous; if none exists, offer to create `docs/decisions/`. Record the decision, the rationale, and the alternative given up.

**When a write fails** (path not writable, tool error), tell the user inline, keep interviewing, and carry the term or decision into the final synthesis so it isn't lost. A failed write never blocks the interview.

## Recognize completion

Stop interviewing when:
- Core user journeys are mapped
- Error handling and edge cases are addressed (or marked TBD appropriately)
- Integration points and dependencies are identified
- Success criteria and metrics are defined
- Scope boundaries are explicit
- All decisions in the decision tree are resolved (decided, deferred, or blocked)

**Also stop when:** the user says "I think that's enough" or "this is helpful"; their answers become consistently confident; the conversation circles without new insight; or enough is captured for the user's stated purpose (even if the spec isn't "complete").

## Determine output format

Pick from the situation:

| Condition | Format | Action |
|-----------|--------|--------|
| User provided a ticket or existing doc | **Update existing artifact** | Integrate findings, mark new sections with "NEW:" prefix, preserve existing structure |
| User needs implementation-ready spec | **Standalone specification** | Use the spec template in `interview-loop.md` |
| Idea is early-stage or exploratory | **Summary for discussion** | Synthesize key insights, list open questions, skip formal structure |
| User asked "is this worth building" | **Diagnostic memo** | Lead with demand evidence, status quo, narrow wedge, risks, and assignment |
| User is diagnosing a stuck operation, queue, or bottleneck | **Constraint interview notes** | Summarize system goal, suspected constraint, evidence, local-optimum traps, next measurement, and assignment |
| User says "this is helpful" / "that's enough" | **No output needed** | The interview itself achieved the goal |

## Chain to next steps

Choose one next action that fits the outcome.

- **Ready to implement.** Hand off to direct implementation or the authorized
  worker workflow. When the user has already given the go-ahead, continue
  without asking again.
- **Scope is too broad.** Use `v1-bare-bones` to identify the smallest useful
  first version.
- **Next move is unclear.** Use `v1-what-next` to choose it from the current
  evidence and constraints.

## Reference files

- [interview-loop.md](references/interview-loop.md) — pre-flight mechanics, multi-round discovery, and the spec template.
- [examples.md](references/examples.md) — examples for pre-flight alignment and multi-round discovery.
