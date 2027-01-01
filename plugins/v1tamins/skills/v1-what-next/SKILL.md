---
name: v1-what-next
description: Use when deciding what to work on next from the current thread or the surrounding project. Triggers on "what next", "what should we do next", or "where were we".
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash(gh pr list *)
  - Bash(gh pr view *)
  - Bash(gh pr checks *)
  - Bash(gh run list *)
  - Bash(gh run view *)
  - Bash(gh issue list *)
  - Bash(gh issue view *)
---
# What Next

Give the user a plan that keeps agents busy until they are back: jobs to start
now, jobs to queue behind them, and the questions only they can answer.

**Change nothing until they approve.** Reading is free. Don't edit files, update
trackers, start agents or contact anyone. If they pair this with an action
("close the ticket, then what next"), do that first, then plan from the result.

For a recap of what changed, use `v1-catch-up`. To choose a skill, use
`v1-menu`.

## 1. Look first

Before you answer, run every read-only check that could change the plan, several
at a time. Never offer a check you could do now. If one would take more than a
few minutes, make it a job. Cover:

- **This thread:** its goal, what is proven, what is left, and what is decided.
  Leave settled decisions alone.
- **Other threads or sessions** you can list: running, waiting on the user, or
  finished but never delivered.
- **Git, PRs, CI and issues:** uncommitted work, unmerged branches, worktrees,
  open PRs and failing checks.
- **The project's own list of work:** the tracker, plan or TODOs its
  instructions name, and recent scheduled runs.

Stay in this project unless the goal depends on another one. Leave out jobs that
are done, running elsewhere or in someone else's hands, judging by who is
assigned and who has been changing it. An open ticket doesn't prove there is
still a problem, so check. If a problem keeps coming back, find out what was
tried and why it didn't hold. Before advising a wait, check the time and whether
the event already happened.

## 2. Choose the work

Finish or unblock the goal first. Then prevent loss: uncommitted work,
unrecorded decisions, an unmerged PR or an uninstalled build. Then take the most
valuable work left in the project. Verify what nobody has checked before it is
sent, merged or released. Once the goal is met, stop polishing it: say the
thread is finished and offer "close" beside the plan.

Make each job an outcome with its own proof: "fix the import and prove it on
last week's file", not "look at the import". Fold small steps into the job they
serve. Fill the time the user will be away, but each job must serve the goal or
fix something you saw. If you can't say what finished looks like, scoping is the
first job. If nothing deserves doing, say so and stop.

Fit any limit the user gives: a quick win for ten minutes, safe unattended work
overnight, a questioned premise when they are stuck.

## 3. Answer

Follow the example at the end, and drop empty sections.

**Write for someone who has forgotten the thread.** Call each thing by what it
does before any nickname, number or path. Say why a job matters unless that is
obvious, and show a small edit word for word.

- **Found:** what shaped the plan, whether anything else is unfinished, and what
  you couldn't check, in two or three sentences.
- **Now:** jobs that can all start at once, long waits first.
- **Queue:** jobs that need an earlier result, in order.
- **Needs you:** only what you can't find out or safely decide, such as taste,
  money, access or a promise to someone. Put this section first when it can't
  wait. Search before you ask the user, or plan to ask anyone else. Say what each
  answer changes, and recommend one. Put the draft, screenshot, clip or diff
  beside it. Plan jobs that leave them only the last step: several drafts
  gathered on one page, or a message saved as a draft where they will send it.
- **Bigger ideas:** one bold idea that would change the result, and one strange
  idea that drops an assumption. Base both on something you saw, and give each a
  first test that one job can finish. Leave them out only when something urgent
  is broken or the user set a tight limit.
- **Road:** the steps from here to finished, in words rather than letters, with
  the user's own in bold.

**Stay under 250 words,** not counting drafts, and go far shorter when one small
job is left or little has changed. Rather than run over, cut the weakest jobs
and say how many you left out. Keep a job's letter until it is done, so "all but
B" still works next time.

**End with an offer that stands on its own,** because these instructions may be
gone by the next turn. In two or three sentences, say what each word does here,
what other people would see change, where it stops, and that you'll come back
with the result and the next plan.

- **"Go"** runs the jobs with your recommended answers, up to something the user
  can review, such as an open PR or a finished draft. Any plain yes to the offer
  means "go". It updates a tracker only if the offer says so.
- **"Ship"** also merges, releases and installs what passes. Offer it only where
  the project lets agents do that. Merge only when every check on the final
  commit has passed, required approvals are in and no review comment is open. If
  there are no checks, run the project's tests or the job's own proof first.
- **"Close"** is for a thread whose goal is met. It saves everything that exists
  only here, such as a decision, a result or a date to check back, where the
  project keeps such things. Then it settles the thread if your app can, or else
  archives it, and stops. Offer it beside "go", not instead, and not while work
  from this thread is still running or unmerged.
- **No word covers** messaging people, spending, deleting data, changing
  access or anything else hard to undo beyond what "ship" lists, even if you
  recommended it. Ask for each by name, with the draft or exact effect.
- The user can pick jobs, add ideas or move the stop: "go on A", "go + D", "go,
  up to the PR". Bigger ideas run only when the user names them, so "all but B"
  leaves them out.
- An answer to a "Needs you" question settles that question. It doesn't start
  the jobs.
- The PR steps above don't need `/v1-land-pr`. If a job belongs to any other
  skill marked `explicit_only`, such as `/v1-review-board`, give the user its
  command instead of doing its work another way.

**Ask on a question card whenever the whole plan can stay on screen.** Text you
write before a card may reach the user as a one-line summary. So find a tool
that displays a message in full, searching if your tools load on demand, and
show the plan and the offer with it before the card. If the question tool
returns at once, ask first and then write them as your reply. If neither is
possible, skip the card.

On the card, ask how far to go, then the "Needs you" questions that fit, with
your recommendation first and options that make sense on their own. If the card
is skipped, dismissed or times out, start nothing, even if the tool says to
proceed. The written offer still stands.

## 4. Do the work

Do exactly the plan they approved, after rechecking anything that may have
changed since. If you can't recover it, restate it first.

- Start the "Now" jobs together if your runtime has subagents, each writer in
  its own worktree. Otherwise take them in turn. The session that starts them
  integrates the results, runs the checks and owns every Git write.
- Start each queued job when its input is ready, without asking again.
- Park a job that needs an answer, carry on with the rest, and ask everything
  together at the end.
- If a job fails, keep finished work and stop only what depends on it.

When the work ends, use this skill again: say what is done, failed and not
started, then give the next plan. Start none of it until they approve.

## Handing off to a fresh session

When a job belongs in a session with no history, read
[cold-handoff.md](references/cold-handoff.md) before drafting. That covers a new
area after the goal is done, a context reset, work that must outlive this
session, and any request for a brief.

## Example

```markdown
**Found:** the import fix passes its tests, but nobody has tried it on a real
file. Another thread finished the new settings page yesterday and never opened a
PR. No other PRs are open. I couldn't see the staging logs.

**Now, at the same time**
- **A.** Prove the import fix on last week's failed file and correct what it
  still gets wrong. Until then, customers can't upload (#212).
- **B.** Review the new settings page, fix what fails and open its PR.

**Queue**
- **C.** After A: draft the note telling customers to retry their import.

**Needs you**
1. When one row in a file is bad, should the import skip it or stop? I'd skip it
   and list it at the end. Last week one bad row blocked 2,000 good ones.

**Bigger ideas**
- **D. Bold:** show a preview before any import saves. First test: a mock-up
  from last week's file.
- **E. Strange:** no file at all, people paste a table. First test: paste three
  real files and count the errors.

**Road:** import proven → settings page reviewed → both released → **you send
the note**

Say "go" and I'll do A to C, skipping bad rows, then bring you the PRs, the note
and the next plan. "Ship" also merges and releases both once their checks pass.
You send the note either way.
```
