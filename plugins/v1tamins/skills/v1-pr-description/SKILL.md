---
name: v1-pr-description
description: Write or refresh a GitHub PR title and visual-first body. Use for PR descriptions, summary diagrams, and evidence or merge-risk updates.
allowed-tools:
  - Bash
  - Read
  - Grep
---
# Write a Visual-First PR Description

Give reviewers a ten-second view of the change, proof that it works, and what
merging it risks. Return a draft unless the user asked you to update GitHub. Use
`v1-land-pr` to open a PR or get it ready for review.

## 1. Read the exact change

Work from a checkout of the PR's repository. Use the PR the user named,
preferably by full URL, or the current branch's PR.

```bash
gh pr view <pr-url> --json number,url,title,body,baseRefName,headRefName,headRefOid,commits
git remote -v | sed -E 's#//[^/@]*@#//#'   # hides any saved token
git fetch --no-tags <base-remote> "refs/heads/<base-branch>"
git rev-parse FETCH_HEAD HEAD
gh api --hostname <host> "repos/<owner>/<repo>/git/ref/heads/<base-branch>" --jq .object.sha
```

Take the host, owner and repository from the PR URL, and fetch from the remote
whose URL points there. In a fork that is usually `upstream`, not `origin`.
Before trusting a local diff, confirm that:

- local `HEAD` equals `headRefOid`;
- `FETCH_HEAD` equals the live base commit from the API. Don't use the PR's
  `baseRefOid`, which can be out of date.

If either differs or the fetch fails, stop and say which. Cached branches such
as `origin/main` are not a substitute. When both match, use those two SHAs:

```bash
git diff --stat <base-sha>...<head-sha>
git diff <base-sha>...<head-sha>
git log --oneline <base-sha>..<head-sha>
```

When `v1-land-pr` asks for a draft before the PR exists, confirm the base
repository, branch and live commit plus the exact head to be submitted, then
return the title and body to it.

Also read the current PR body, the repository's PR template and guidance, and
the checks that were run.

## 2. Draft

Keep the title short and specific, with any required issue key and the
repository's title style.

If there is a template, keep its headings, required fields and wording. Always
keep accurate checklist state, reviewer notes and linked tickets, and correct
claims the diff no longer supports. Without a template, use these three headings.

### `## Summary`

One or two sentences beside the smallest visual that makes the change obvious.
Don't list every file or retell the implementation.

| Change | Visual |
| --- | --- |
| Logic or branching | Pseudocode |
| Control flow | Call tree |
| UI structure | Component tree |
| File layout or refactor | Shallow file tree |
| Before and after | Small `diff` sketch |
| Interaction or data flow | Small Mermaid diagram |

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
```

In Mermaid, use neutral node IDs such as `n1`, because words like `call`, `end`
and `graph` break it. Quote labels that contain special characters. If you can't
check that it renders, use a text sketch.

### `## Evidence`

Show a real before and after: screenshots of the same state, a focused test that
fails before and passes after, or exact command output. Label each result with
its revision. Report only what was observed, and name any run or capture that is
missing. Check that reviewers can open every link.

### `## Merge Danger`

- **Door:** `two-way` if a revert restores the old behavior, or `one-way` if
  effects last. Give the recovery step or say why there isn't one.
- **Blast Radius:** which users, callers, data or workflows break if this is
  wrong, and any limit you verified.

## 3. Return or post

Check the PR's head and base again. If either moved, refresh the diff and the
evidence. For a draft request, return the title and body.

When the user asked you to update GitHub, write the body to a temporary file, then:

```bash
gh pr edit <pr-url> --title "<title>" --body-file <body-file>
gh pr view <pr-url> --json title,body
```

Compare what GitHub returns with the draft. If the edit or the check fails,
return the draft with the exact error and say GitHub's state is unverified.
