# Handing off to a fresh session

Use this only when the next session will have none of this conversation. Write
one brief, for the most important job that belongs there.

## The brief

Keep it to 120–250 words. Point to files and links instead of pasting code.
Leave out secrets and phrases like "as we discussed".

```markdown
Goal: [what to achieve and why it matters]
Context: [repo-relative paths, branch, commit, PR or issue, uncommitted work, and decisions made only in this thread]
Done looks like: [the deliverable and where to stop]
Avoid: [approaches already tried or ruled out; omit if none]
Check your work: [the test or review to run before reporting]
```

Above it, add a line or two closing out this thread.

## Is it ready?

- **A person will be there:** if real unknowns remain, end the brief with
  "Before you start, ask me up to five questions about anything unclear."
- **Nobody will be there:** never include that line, because the run would
  stall. Write in the default you chose. List exactly what the user approved,
  and forbid any other push, merge, release, message, deletion, spending or
  access change. If an unknown has no safe default, ask the user now and hold
  the brief until they answer.

## Offer to start it

Offer to start the session only when your host can open an independent session
that the user can visit and that outlives this one. Subagents don't count. The
host must also honor everything you state. Otherwise give the brief to paste.

First check the target checkout's Git status. Then state, under the brief:

- **Project,** by default this one.
- **Model,** by default the current one, if the host documents that it carries
  over.
- **Workspace,** by default a new worktree from the default branch. Use the
  current commit only to continue this branch, and a shared checkout only when
  it is clean and nobody else is writing to it.

A new worktree doesn't include uncommitted files. If the brief needs them, get
them committed first or say what is missing.

When something in this thread also needs closing, give it its own letter in the
plan. Say whether closing it is a local edit or a remote update.

## When the user confirms

1. Make the brief match what they approved.
2. If they also approved the close-out, finish and verify it first.
3. Check the target, base branch, other writers and required files again, even
   if you just did. If the user changed the target, make sure the brief still
   fits it. Stop and ask if anything no longer matches.
4. Start the session and return its link, project, model and workspace.

If the result is unclear, look for the session before trying again, because a
retry can create a second one. If starting fails, give the exact error and the
brief to paste. Don't fall back to a shared checkout or do the work here.

## Example

The bigger ideas and the road are left out here to keep it short.

````markdown
**Found:** the sync fix is merged and installed, and this morning's run passed.
Its ticket is still open.

**Now**
- **A.** Close the sync ticket on GitHub.
- **B.** Fix the webhook timeouts in a fresh session, with this brief:

```markdown
Goal: Fix webhook retry timeouts (#412) so failed deliveries stop blocking the worker queue.
Context: Start in worker/hooks.py and tests/test_hooks.py, then read the last three logs in logs/hooks/. Keep the current backoff rules.
Done looks like: Cause confirmed, smallest fix made with a regression test, suite passing. Stop before pushing.
Avoid: Raising the global HTTP timeout. #389 rejected that because it starves workers.
Check your work: Show the timeout test failing before the fix and passing after.
```

Say "go" and I'll close the ticket, then start B in a new worktree from `main`
with the current model. Its results will arrive there, not here. "Go on B"
leaves the ticket open.
````
