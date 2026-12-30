---
name: v1-what-next
description: Use when deciding what to work on next from the current thread or the surrounding project. Triggers on "what next", "what should we do next", or "where were we".
allowed-tools:
  - Read
  - Grep
  - Glob
---
# What Next

Recommend the one move that matters most now, based on what is true now.

**This turn is read-only.** Don't edit files, update trackers, start agents or
contact anyone. If the user pairs this with an action ("close the ticket, then
what next"), do that action first, then recommend from the result.

Use `v1-catch-up` for a recap of what changed, `v1-menu` to choose a skill, and
a planning skill when the user needs a plan.

## 1. Find the candidates

Start with the thread: its goal, what is finished and proven, what is left, and
decisions already settled. Leave settled decisions alone.

Look beyond the thread only when its goal is done, nothing useful is left, or
the user asks about the project. Find where the project keeps its work: first
an owner the thread names, then project instructions, then open issues, PRs,
plans or TODOs. Stop at the first relevant source, name it, and say the item is
from outside the thread. If nothing deserves doing, say so. Never invent work.

## 2. Check the facts that decide it

If another person, session or scheduled run could have changed something your
pick depends on, look at the live source: git, PR and CI state, messages, the
installed version, or run results. Before advising a wait, check the time and
whether the event already happened. Reuse checks from this turn and stop when
you can choose. Name anything you couldn't check.

## 3. Choose

In order:

1. **Finish or unblock the goal.** If the next step sends, merges, releases or
   closes something that nobody has verified, verifying it comes first.
2. **Prevent loss:** uncommitted work, unrecorded decisions, or a missing last
   step such as an unmerged PR or an uninstalled build.
3. **The most valuable remaining work.**

Before settling, ask whether one move covers several items, whether the plan
rests on something stale, and whether the goal is already met. If it is, say
stop. If you can't say what finished looks like, recommend scoping instead.

Then make the most of everyone's time:

- **Start waits early.** A quick message or run that starts a long wait goes
  first.
- **Pair every wait with work.** When the pick needs the user, another person or
  an event, name the best thing an agent can do meanwhile. If there is none, say
  so.
- **Shrink the user's part.** If an agent can turn a review into a small
  decision, recommend that first.
- **Batch safe steps.** Put consecutive reversible steps, including local tests,
  into one offer that ends at the next gate: a user decision, an unclear
  failure, or anything external or hard to undo.
- **Group decisions.** Number the ones that block, each with your recommended
  answer. State defaults for the rest.

Fit any limit the user gives: a quick win for ten minutes, safe unattended work
overnight, a questioned premise when they are stuck.

## 4. Answer

Aim for **80–150 words**: 50–100 when only a little changed, up to 180 for
several tracks with a draft. Write for someone who knows the project but missed
the last few turns. Say what changes in plain words before any ID or path, and
state each fact once.

```markdown
**Next:** [one action or batch, who does it, and your recommendation]

**Why:** [what it unblocks or prevents, and what you checked or couldn't]

**Also on the table:** [only for a close call or parallel agent work]

**Needs you:** [only if not already covered above]
```

Drop empty sections. Give one pick unless the user asks for options. Take a
position: never open with "You decide whether". When a person needs a short
message, include a two- or three-line draft. With three or more steps or
parallel tracks, add a one-line progress strip: `[✓] built → [▶] review → [ ] release`.

**End with an offer that stands on its own,** because these instructions may be
gone by the next turn. When an agent can do the work, say in one sentence what
it will do, where, and where it will stop.

- Offer a plain "go" only when exactly one move is on offer. Otherwise give each
  its own handle, such as "go on 2" or "close".
- Say whether closing something means a local edit or a remote update.
- If the next step belongs to a skill marked `explicit_only`, give the user its
  command, such as `/v1-land-pr`. Don't offer "go" for it or do its work another way.
- Propose parallel agents only for truly independent work. Give each writer its
  own worktree, or run them in turn. The session that starts them integrates
  the results, runs the checks and owns every Git write.

On "go", do exactly the latest offer and stop at its gate. If you can't recover
that offer, restate it first. If a step fails, keep finished work, stop what
depends on it, and say what is done, failed and not started.

## Handing off to a fresh session

When the next move belongs in a session with no history, read
[cold-handoff.md](references/cold-handoff.md) before drafting. That covers a new
area after the goal is done, a context reset, overnight or unattended work, and
any request for a brief.

## Example

A client email is due today and its numbers haven't been reviewed since a
formula change:

> **Next:** Let me check both pricing sheets before you send the email.
>
> **Why:** It's due at 5pm, and nobody has reviewed the numbers since
> yesterday's formula change. A wrong price would reach the client.
>
> Say "go" and I'll recalculate both sheets read-only and list any differences.
> I won't touch the draft or send anything.
