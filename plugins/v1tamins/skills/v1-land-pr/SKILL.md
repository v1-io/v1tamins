---
name: v1-land-pr
description: Open a draft PR or get a branch ready for review. Explicit workflow for commit, push, PR creation, CI, and review feedback.
disable-model-invocation: true
allowed-tools:
  - Bash
  - Read
  - Edit
  - Grep
  - Write
  - Skill
---
# Land PR

Take finished work to a pull request a person can review: commit, push, open a
draft, get the checks passing and the feedback answered, then mark it ready.

- **Never merge, and never force-push.**
- **Draft only:** if that is all the user asked for, stop after step 3.
- **Push fixes at most three times.** Count every push that answers a failed check
  or a review finding. The first push of finished work doesn't count. Start at 0,
  unless this run continues an earlier one on the same PR. Then start at that
  run's count, which the caller or handoff gives as `remediation_pushes_used`, and
  if you can't find it, stop before pushing a fix. Return the count and the head
  commit whenever you stop.

## 1. Find the PR and its base

1. Run `git status --short --branch`. Note which changes belong to this work and
   leave the others alone.
2. From the remotes and GitHub, work out which repository the PR opens in and
   which one receives the push. In a fork they differ.
3. Look for an open PR from that exact branch and repository:

   ```bash
   gh api --hostname <host> --method GET repos/<base-owner>/<repo>/pulls \
     -f state=open -f head=<head-owner>:<branch> \
     --jq '.[] | {url: .html_url, from: .head.repo.full_name, base: .base.ref, draft}'
   ```

   Always give `<head-owner>`, or GitHub returns every open PR. Reuse a single
   match whose `from` is the repository that receives the push. Stop if the lookup
   fails or several match. If the user wants only a draft and this PR is already
   out of draft, stop and say so.
4. Use the existing PR's base branch, then the one the user named, then the
   default from `gh repo view <host/owner/repo> --json defaultBranchRef`. If none
   of these settles it, or the choice decides what gets released, ask. Never guess
   `main`.
5. Stay on the feature branch. From a detached checkout, or a shared branch such
   as the default, create one that follows the repository's naming and keeps
   uncommitted work. If the shared branch holds commits its remote doesn't have,
   confirm they belong here first. If there is nothing to ship, stop.

## 2. Commit and push

1. Read the diff and run the quickest check that covers it.
2. Stage only this work, and read `git diff --cached` for secrets and stray
   changes. Write a commit message that says what the change does for its users.
   If a hook fails, fix the cause. Don't bypass it.
3. Look up the branch you will push to. If the remote answers that it doesn't
   exist yet, there is nothing to compare. Otherwise fetch it. If a PR exists, the
   branch must be at the PR's `headRefOid`. Push only when yours is ahead of it. If
   yours is behind or has diverged, stop and report both commits, and bring in the
   remote ones only if the user allows it.
4. If a PR exists, read its head once more, and repeat the comparison above if it
   moved. Then run `git push -u <head-remote> HEAD:<head-branch>`. If the push is
   rejected, stop and report it. If there is nothing new to send, skip the commit
   and the push.

## 3. Open the draft

Look for the PR again as in step 1, and create one only when that lookup works and
finds nothing. Write the title and body with `v1-pr-description`.

```bash
gh pr create --repo <host/base-owner/repo> --base <base-branch> \
  --head <head-owner>:<head-branch> --draft --title "<title>" --body-file <body-file>
```

Leave out `<head-owner>:` when the branch is in the same repository. This command
can't open a PR from a fork that an organization owns. Use the API there:

```bash
gh api --hostname <host> repos/<base-owner>/<repo>/pulls -F draft=true \
  -f base=<base-branch> -f head=<head-owner>:<head-branch> \
  -f title="<title>" -F body=@<body-file> --jq .html_url
```

Read the PR back with
`gh pr view <pr-url> --json url,baseRefName,headRefOid,isDraft,title,body` and
confirm the base, the pushed commit and the draft state. If you reused a PR whose
description is empty or out of date, refresh it with `v1-pr-description`.

For a draft-only request, stop here and say that checks and review are still to
come.

## 4. Wait, then fix

Don't poll. If your host can watch a pull request and wake you, use that.
Otherwise run `gh pr checks <pr-url> --watch` as a background command. It fails at
once if no checks exist yet, so give a fresh push a minute first.

When you are woken, use `v1-address-review` to collect and work through
everything: failed checks, threads, reviews and comments, whoever wrote them.
Running this workflow authorizes the commits, pushes, replies and thread
resolutions that takes. Use `v1-debug` when the cause of a failure isn't clear.

Push fixes as in step 2, then wait again. After three, stop and report what still
fails.

Automated reviewers often finish after the checks. If one reviewed an earlier
commit here, or usually reviews this repository's PRs, and hasn't reached the
newest commit, give it about 15 minutes more. Some start only once the PR leaves
draft, so if it stays silent, go on and say in your report that it hasn't reviewed
this commit.

## 5. Mark it ready

When the checks on the newest commit are done and you have posted your replies,
collect the feedback one last time with `v1-address-review`, adding `--all`.
Confirm that every review summary, comment and note on a passing check has an
answer, and so does any late reply on a resolved thread. The command below can't
tell.

Then give that command the commit you worked on and the feedback fingerprint from
this last ledger. If the ledger shows another commit, go back to step 4. Use the
[resolver](../../scripts/resolve-skill-root.sh) from the package that loaded this
skill to find [pr_review.py](../v1-address-review/scripts/pr_review.py). Set
`PLUGIN_ROOT` to that package's absolute path, two levels above this skill's
directory:

```bash
REVIEW_ROOT="$("${PLUGIN_ROOT:?}/scripts/resolve-skill-root.sh" v1-address-review scripts/pr_review.py)" || exit 1
python3 "$REVIEW_ROOT/scripts/pr_review.py" ready <pr-url> --expected-head <your-commit> \
  --expected-feedback <fingerprint> --mark-ready
```

If nothing blocks the PR, it takes it out of draft, confirms that and exits 0.
Otherwise it leaves the PR alone and lists the blockers: a newer commit, feedback
you haven't read, a check that failed or is pending, a required check that was
skipped or never reported, no checks at all, or an open thread, including an
outdated one.

- **Settle each blocker,** then run it again.
- **To accept one as it is,** such as a thread waiting for the reviewer to decide,
  add `--allow "<id>" "<reason>"` and report it.
- **An optional check that failed or is still running** can be accepted only if you
  can show that it has nothing to do with this change, and "no checks" only if the
  repository has none. Otherwise fix it, or ask the user.
- **A required check that was skipped or never reported** may only be waiting for
  the PR to leave draft. Accept it if you can point to the line in its workflow
  that says so, and confirm that it starts once the PR is ready. Otherwise leave
  the PR in draft and ask the user. One that failed or is pending can't be
  accepted.
- **If it returns an `error`,** look at the PR before you say what state it is in.

## Report

- the PR link, and whether it is a draft or ready for review
- the checks, and any failure you accepted or couldn't fix
- what you fixed, declined and left open, with the reason for each open thread
- how many fix pushes were used and are left, and the head commit
- anything you couldn't do or confirm

Leave tickets alone unless the user asked for an update and the project says how
to make one.
