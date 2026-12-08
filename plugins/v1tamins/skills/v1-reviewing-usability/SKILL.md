---
name: v1-reviewing-usability
description: Use when reviewing a UI, product flow, prototype, or form for usability and user-error risk. Triggers on "review this UI", "usability review", or "confusing interaction".
allowed-tools:
  - Bash
  - Read
  - Grep
  - Glob
---
# Reviewing Usability

Review an interaction for whether a real user can discover what to do, do it correctly, understand what happened, and recover when things go wrong.

This is a review-only skill: follow the shared [review skeleton](references/review-skeleton.md) for posture, the findings-first output format, and severity tiers. This skill's lens is Norman's action cycle — can a real user discover what to do, do it correctly, understand what happened, and recover when things go wrong?

## Quick Start

For a product surface, prototype, screenshot, app flow, form, dashboard interaction, admin tool, or physical/digital control:

1. Identify the users, their concrete goal, and their starting context.
2. List the paths the review covers, each to its true end state.
3. Open the actual rendered or visible surface and operate it along each path; do not review only source code, alt text, or requirements if the interaction can be used.
4. Walk the action cycle: goal, plan, specify, perform, perceive, interpret, and compare.
5. Check discoverability, signifiers, mappings, feedback, constraints, conceptual model, and error recovery.
6. Return findings first, ordered by severity, with concrete fixes and validation checks.

When the agent that built the surface hands you the review, use the [fresh-eyes walk-through](#fresh-eyes-walk-through).

## What To Review

Review every visible or implied step in the interaction:

- Controls, labels, affordances, icons, buttons, gestures, keyboard shortcuts, and disabled states.
- Entry points, empty/loading/error states, success states, confirmation states, and recovery paths.
- Form fields, validation, defaults, destructive actions, permissions, and mode switches.
- Navigation, hierarchy, object relationships, state changes, and system-generated feedback.
- Copy that explains what something is, what will happen, or what already happened.

If the surface is not visible, first try to render or open it. If rendering is blocked, say exactly what was reviewed instead.

## Review Workflow

### 1. Establish The User Task

Extract or infer:

| Field | Questions |
| --- | --- |
| User | Who is trying to do the task, and what do they already know? |
| Goal | What outcome are they trying to produce? |
| Context | What happened just before this surface appears? |
| Stakes | What happens if the user gets it wrong, gives up, or misunderstands state? |
| Success | How should the user know they are done? |

Take the users from the project's own documents, such as `STRATEGY.md`, `PRODUCT.md`, or persona files. When none exist, infer the users and say so. Consider both a first-time user and one who does the task often.

If the task is unclear, mark that as a finding before discussing layout, copy, or style.

### 2. Map The Paths

Before you walk, list each path the review covers: where the user arrives, each action, each branch (validation error, empty, no permission, failure), and the true end state. Scale the list to the change; a small change gets one short list.

### 3. Action-Cycle Walkthrough

Walk each path from the user's point of view using the shared [interaction review taxonomy](references/interaction-review-taxonomy.md). Use its action-cycle stages to find gulfs of execution and evaluation.

Operate the surface when you can open it: click, type, and submit. Follow each path to its true end state, not to the first sign of success: the user lands in the right place with the right item in view, and saved data shows everywhere it should. Never send real email, payments, or messages to real people; mark that step "needs a person" and continue.

For a task the user does often, do it three times in a row. On the second and third run, record each wait, extra step, reset filter or scroll position, and default that must be changed again.

### 4. Discoverability Pass

Use the taxonomy's discoverability mechanisms to name the exact failure: affordance, signifier, mapping, feedback, constraint, conceptual model, or knowledge-in-the-world gap.

Do not stop at "the button should be clearer." Explain why the user would mispredict the outcome.

### 5. Error-Design Pass

Treat user mistakes as design evidence before treating them as user failure. Use the taxonomy's error modes and fix priority to separate slips, mistakes, mode errors, memory burdens, irreversible actions, automation surprises, and extreme-input failures.

### 6. Redesign Recommendations

For each actionable issue, propose the smallest change that fixes the user-task failure.

Avoid generic advice such as "make it intuitive" or "improve UX." Tie every fix to the user's goal, predicted action, observed confusion, or failure mode.

## Fresh-Eyes Walk-Through

Use this mode when the agent that built the surface hands the review to you. That agent knows its brief, so it cannot see where the screen depends on that knowledge.

The caller sends only:

- how to open the surface: a URL, a route, or a command;
- who the user is and what they already know;
- the user's goal;
- the paths the change touched, by entry point.

The caller sends nothing about the brief, the build, or the code. Run the workflow above with only the screen and that goal. Also record each point where you needed knowledge the screen did not give, each moment you hesitated, and each piece of text you would skip. Read the code or the brief only after the walk-through, to explain a finding. If you saw either before the walk-through, say that the walk was not done with fresh eyes.

The review stays review-only; the caller makes the fixes.

## Output Format

Use the Output Format in the [review skeleton](references/review-skeleton.md). This skill adds one section after **What Works**:

```markdown
## Paths And Action-Cycle Map

| Path | Entry Point | End State Reached? | Branches Walked |
| --- | --- | --- | --- |

| Stage | User Expectation | Surface Signal | Risk |
| --- | --- | --- | --- |
```

List every path from step 2, including any you could not walk, and say why in **Data Gaps**. When the review covers more than one user, name the user each finding affects. List each step marked "needs a person" under **Data Gaps**.

Severity tiers follow the skeleton; in this skill:

- **Critical:** likely to cause irreversible harm, data loss, security/privacy error, money-movement error, or dangerous misuse.
- **High:** blocks the primary task or causes a likely serious mistake.
- **Medium:** creates confusion, hesitation, wrong turns, or avoidable support burden.
- **Low:** polish issue with a clear readability or learnability benefit.

Residual risks to list when there are no findings: uninspected mobile state, unavailable permissions, missing analytics, or untested novice users.

## Review Checks

Before finalizing, ask:

- What does the user believe they can do from this surface?
- What action will the user try first, and why?
- What feedback confirms the action succeeded, failed, or is still pending?
- What state, scope, object, mode, or permission is invisible but necessary?
- What failure would be blamed on the user even though the interface invited it?
- What cues could be moved from memory into the world?
- Did the review inspect the rendered interaction, not just implementation or requirements?
- Did each path reach its true end state, including the error, empty, and no-permission branches?

## Chaining

- Use `v1-testing-prototypes` when the goal is to plan or synthesize live user sessions.
- Use `v1-reviewing-data-graphics` for charts, quantitative dashboards, and metric displays.
- Use `v1-debug` when the confusing interaction has already produced a production failure, support incident, or reproducible bug.
- Use `v1-prd` after the review reveals requirements, states, or edge cases that must be specified.

## When Not To Use This Skill

- Do not use for live prototype-test planning or synthesis; use `v1-testing-prototypes`.
- Do not use for chart or metrics truthfulness reviews unless the main issue is interaction; use `v1-reviewing-data-graphics`.
- Do not use for production bug root-cause work; use `v1-debug`.
- Do not use for broad product viability or customer-demand questions; use `v1-learning-from-customers` or `v1-strategy-review`.

## Examples

**Ambiguous destructive action**

Finding: A delete action appears beside multiple objects, but the confirmation does not name the selected object or recovery path.

Fix: Name the object, show the consequence, require confirmation only at the destructive boundary, and provide undo when feasible.

**Missing async feedback**

Finding: A save button returns to its idle state while the request is still pending, so users click repeatedly or navigate away.

Fix: Show pending state, disable duplicate submit, report success or failure, and preserve user input on failure.

**Poor control mapping**

Finding: A row of toggles controls a different row of settings below it, forcing users to infer which toggle affects which object.

Fix: Place each control next to the object it controls or group the controlled object and control in one repeated unit.
