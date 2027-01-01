---
name: v1-interview-me
description: Interview the user to align before work, shape an idea, or write a PRD or spec. Triggers on "interview me", "align before", "help me spec this", or "write a PRD".
allowed-tools:
  - Bash
  - Read
  - Grep
  - Glob
  - AskUserQuestion
  - Skill
---
# Interview Me

Settle the choices only the user can make, so the work doesn't have to be redone.
Look up everything else.

If they asked for a PRD, requirements or a spec, read
[spec.md](references/spec.md) first. It says when a draft can go ahead without an
interview.

## 1. Look first

Read what the user gave you, then the code, docs, tickets and Git state that bear
on it. If you can find the answer, don't ask. Treat what the user already said as
settled, and reopen it only when the evidence conflicts with it.

## 2. Ask in one batch

Pick the 3–6 open choices most likely to cause rework, a bad tradeoff or a
surprise. Ask fewer if fewer qualify, and none if none do. When several agents
will work at once, check who owns which files, the order of integration and any
shared checks, and ask only where the user has to decide.

Number the questions and send them together. For each one:

- **Name what would change,** in everyday words: "Where should the new column
  appear?", not "Column placement strategy".
- **Offer real alternatives** as A, B and C. Put your default first, mark it
  `(Recommended)`, and say what it gains and costs. If you have no preference,
  say so instead of making one up.

Hold back a question that depends on another answer until you have that answer.
Use a question card if it can show the whole batch, and make each question clear
on its own, because text above a card may be hidden. Otherwise send one chat
message. Then stop and wait.

One line is enough to answer: `1A, 2B, default rest — go` picks A and B, takes
your defaults for the rest, and approves the next step you named, but nothing after
it. A choice the user passes over without accepting the default stays open.

## 3. Close every choice

Each one ends as **decided**, **deferred** or **blocked** on something you name.
Ask again only about what the answers opened or changed.

- **"It depends":** ask on what, then settle each case.
- **"I don't know":** propose an answer and why, or the quickest way to find out.
- **Two answers clash,** or the code contradicts one: say so and ask which holds.
- **An answer changes one you already settled:** list the choices as they now stand
  before you go on.
- **The goal has shifted:** say the new goal and confirm it before you go on.

Stop when nothing open would change the work, or when the user has had enough.

## 4. Hand over what they need

- **To start work:** an **Alignment Contract**, short enough to paste into a
  worker's brief. List the settled choices, what is out of scope, when to stop
  and come back, and the next action. If the user already said go, start that
  action without asking again.
- **To build from a document:** the PRD or spec from
  [spec.md](references/spec.md).
- **To think something through:** a short summary of what is clear, what is still
  open, and one next step.

If the scope is too big, `v1-bare-bones` finds the smallest useful version.

## Bigger questions

- **Is it worth building?** Look for demand, not praise: the last time the
  problem happened, what people do about it today and what that costs them, and
  whether anyone has paid or committed. "I would use it" isn't evidence. Finish
  with what the evidence supports, the smallest version worth testing, and the
  test.
- **Is it an idea to play with?** Ask what they'd be excited to show someone this
  week, what already comes close, and what should be different.
- **Is something stuck,** such as a queue, or a process where everything is
  urgent? Settle what the whole system is for, then find the one step that limits
  it: where work piles up, and what sits idle after it. Protect that step before
  adding capacity. Finish with what to measure next.

## Keeping a record

Write nothing to the repository by default. If the user wants a glossary or
decision records kept, read [with-docs.md](references/with-docs.md) before the
first question. If the project already keeps them and the interview settled
something that belongs there, offer once at the end to add it.

## When another skill calls

Another skill, such as `v1-explainer-video`, can run this interview for its own
choices. It supplies what is already known, the choices to settle with a
recommended answer for each, its limits on rounds and questions, and any way to
skip. Run steps 2 and 3 on those choices only, and offer the skip option in every
round. Return each choice as decided, deferred or blocked. The calling skill owns
everything else.

## Example

> I read the export code and #212. Three choices would change the build.
>
> **1. Which rows go in the file?**
> A. The rows on screen (Recommended): matches what people see, but they must
> clear their filters to get everything.
> B. Every row: simpler, but a surprise for anyone who filtered first.
>
> **2. What happens above 50,000 rows?**
> A. Email a link when it's ready (Recommended): nothing times out, but it needs
> a background job.
> B. Ask them to filter first: ships today, but blocks your largest accounts.
>
> **3. Who can export?**
> A. Anyone who can see the list (Recommended): no new permission to build.
> B. Admins only: safer if the list holds personal data.
>
> Reply like `1A, 2B, default rest — go`. "Go" means I build it and show you the
> result.
