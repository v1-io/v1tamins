---
"v1tamins": minor
---

Remove 5 skills: v1-html-it, v1-prd, v1-review-board, v1-canon2skill and v1-menu. Rewrite v1-refine, v1-address-review, v1-deep-research and v1-interview-me, and update v1-land-pr, v1-phone-a-friend, v1-taste-buds, v1-skilling-it, v1-reviewing-data-graphics and v1-explainer-video.

What to use instead:

- v1-html-it: ask for the page, report or walkthrough you want. v1-taste-buds designs it and publishes it with your host, such as Claude artifacts, or writes one HTML file if you ask for a file or need it offline. Pages no longer go to `artifacts/html-it/` by default. v1-reviewing-data-graphics keeps the chart checklist.
- v1-prd: v1-interview-me writes the PRD or spec and returns a draft. It goes on a ticket only when you ask, as a comment unless you say to replace the text. In Codex, call it by name, because Codex 0.176 and later show the model each skill's name without its description by default.
- v1-review-board: v1-phone-a-friend now takes two or more reviewers.
- v1-canon2skill: v1-skilling-it finds skill ideas in a book, article or set of notes.
- v1-menu: describe the job in plain language, or look it up in the README tables.

What changes in use:

- v1-refine writes a second draft of work that was patched over several rounds. It reads the commits and review threads for the reasons behind odd-looking code, replaces the parts that kept growing, finishes changes that stopped partway, and runs both drafts on the same inputs. The quality, deslop and hindsight modes are gone. On a branch that hasn't merged it may fix an error the first draft hid, and it lists every behavior change.
- v1-address-review reads pull requests through one smaller script, `pr_review.py`, which replaces `fetch-review-ledger.py` and `pr-review-ops.py`. Commit statuses and unresolved threads on outdated code now show up without asking, and minimized comments are hidden unless you add `--all`. Emoji reactions and the special handling for one review bot's comments are gone.
- v1-land-pr keeps the PR in draft if anyone wrote something after it last read the feedback. It waits for your host or `gh pr checks --watch` to report instead of looking again every few minutes. A required check that never reported now blocks the PR from being marked ready, as a skipped one already did, unless its workflow shows that it waits for the PR to leave draft. An optional check that failed or is still running can now be accepted, if the agent can show that it has nothing to do with the change and says so in its report. The file of recorded decisions is gone, so the agent confirms that every finding has an answer. The skill still opens a draft first, never merges, and stops after three fix pushes.
- v1-deep-research no longer has quick, standard and deep modes, source quotas or the `--quick`, `--deep` and `--compare` flags. It stops when every part of the question has its own evidence and new sources no longer change the answer, reopens the source behind each claim the conclusion depends on, and accepts local files as sources. It still lists them in `sources.json`, which no longer has a fixed layout. `check_citations.py` replaces `validate_report.py` and checks only citations and links, not section names, length or placeholder text.
- v1-interview-me asks its main questions in one batch, whatever the interview is for, and "go" approves only the next step it named. It no longer offers a glossary at the start. Ask for one, or for decision records, if you want them kept. If the project already has them, it offers once at the end to add what was settled.
- v1-taste-buds finishes one version of a report, a document or an explainer page instead of offering three looks, unless you ask for options.
- v1-explainer-video uses your host's own video maker when that fits the brief.
