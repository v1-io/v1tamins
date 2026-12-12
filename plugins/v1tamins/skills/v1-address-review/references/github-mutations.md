# GitHub replies, resolutions, and reactions

Load this reference when authorized to post a reply, resolve a review thread,
or add a reaction. Resolve [pr-review-ops.py](../scripts/pr-review-ops.py)
with the [loaded package's resolver](../../../scripts/resolve-skill-root.sh)
using `v1-address-review scripts/pr-review-ops.py`. Set `SKILL_ROOT` to
the returned directory or stop on failure. Use `describe-schema` for the contract.
Use PR URLs, `headRefOid`, and comment or thread IDs from the ledger. For
multiple PRs, verify that the selected handle and action were approved first.

Every write command requires `--expected-head <headRefOid>` and fails closed
with structured JSON (`head_sha_mismatch` or `head_unreadable`) if the live PR
head moved or cannot be read. When a head change blocks writes, rebuild the
ledger and revalidate dispositions before retrying. Record any GitHub error as
blocked and keep the exact error for the handoff.

## Reply

Use a brief disposition: "Fixed" (note any adjusted approach), "Skipped" with a
current-code reason, "Addressed" with the adjusted approach, or "Could not
verify" with the missing evidence or specific failure. Record the returned `url`
in the ledger.

Reply inline to the original comment in a line-specific thread:

```bash
"$SKILL_ROOT/scripts/pr-review-ops.py" reply "$PR_URL" \
  --expected-head "$HEAD_SHA" --comment-id "$COMMENT_ID" --body "$BODY"
```

Post one linked PR-level summary comment for issue comments, submitted reviews,
checks, and aggregate findings that lack inline reply endpoints. Link each
addressed review, check, or comment, including repeated aggregate rounds, and
record each disposition (pass `--body-file "$BODY_FILE"` for multi-line bodies):

```bash
"$SKILL_ROOT/scripts/pr-review-ops.py" reply "$PR_URL" \
  --expected-head "$HEAD_SHA" --pr-comment --body-file "$BODY_FILE"
```

## Resolve a review thread

After a clear reply, resolve a review thread when the finding was fixed, already
fixed at the current head, or confirmed false positive. Resolve older duplicate
or outdated threads only after the equivalent current finding is handled. Leave
partial, blocked, ambiguous, and waiting-on-reviewer threads open. GitHub
resolution applies only to review threads.

```bash
"$SKILL_ROOT/scripts/pr-review-ops.py" resolve-thread "$PR_URL" \
  --expected-head "$HEAD_SHA" --thread-id "$THREAD_ID"
```

The helper verifies the returned thread ID and `isResolved: true` on the PR's
host and fails closed otherwise.

## React

Use `+1` for useful, valid, actionable comments after fixing or accepting the
finding. Reserve `-1` for verified bot comments that are materially false,
misleading, or unactionable. For good-faith human feedback, use a written
explanation. Skip mixed, ambiguous, and conversational comments, and react to an
aggregate issue comment only when the comment as a whole warrants it.

```bash
# Line-specific review comment (--issue-comment-id for PR-level comments):
"$SKILL_ROOT/scripts/pr-review-ops.py" react "$PR_URL" \
  --expected-head "$HEAD_SHA" --review-comment-id "$COMMENT_ID" --reaction +1
```

The helper checks the current actor and paginated reactions to skip duplicate
writes (`skipped_already_present`), rechecks `headRefOid` immediately before
posting, and verifies the returned actor and content. Keep skipped and failed
reactions visible in the ledger.
