---
"v1tamins": minor
---

Remove 6 skills: v1-html-it, v1-prd, v1-refine, v1-review-board, v1-canon2skill and v1-menu. Rewrite v1-address-review, v1-deep-research and v1-interview-me to be much shorter, and update v1-land-pr, v1-phone-a-friend, v1-reviewing-data-graphics and v1-explainer-video.

What to use instead:

- v1-html-it: ask for the page, report or walkthrough you want. v1-taste-buds designs it and puts it on your host's page tool, such as Claude artifacts, or in one HTML file. Pages no longer go to `artifacts/html-it/` by default. v1-reviewing-data-graphics keeps the chart checklist.
- v1-prd: v1-interview-me writes the PRD or spec and returns a draft. Its steps for posting one to a tracker are gone, so ask for that separately. In Codex, call it by name, because Codex 0.176 and later show the model each skill's name without its description by default.
- v1-refine: v1-bare-bones, or a cleanup command your host has, such as `/simplify` in Claude Code.
- v1-review-board: v1-phone-a-friend now takes two or more reviewers.
- v1-canon2skill: v1-skilling-it finds skill ideas in a book, article or set of notes.
- v1-menu: describe the job in plain language, or look it up in the README tables.

What changes in use:

- v1-address-review reads pull requests through one smaller script, `pr_review.py`, which replaces `fetch-review-ledger.py` and `pr-review-ops.py`. Commit statuses and unresolved threads on outdated code now show up without asking, and minimized comments are hidden unless you add `--all`. Emoji reactions and the special handling for one review bot's comments are gone.
- v1-land-pr waits for your host or `gh pr checks --watch` to report instead of looking again every few minutes. A required check that never reported now blocks the PR from being marked ready, as a skipped one already did. You can accept either with a stated reason, as you can an open thread or an optional check that failed. The file of recorded decisions is gone, so the agent confirms that every finding has an answer. The skill still opens a draft first, never merges, and stops after three fix pushes.
- v1-deep-research no longer has quick, standard and deep modes, source quotas or the `--quick`, `--deep` and `--compare` flags. It stops when new sources stop changing the answer, reopens the source behind each claim the conclusion depends on, and accepts local files as sources. `check_citations.py` replaces `validate_report.py` and checks only citations and links, not section names, length or placeholder text.
- v1-interview-me asks its main questions in one batch, whatever the interview is for. It no longer offers a glossary at the start. Ask for one, or for decision records, if you want them kept. If the project already has them, it offers once at the end to add what was settled.
- v1-explainer-video uses your host's own video maker when that fits the brief.
