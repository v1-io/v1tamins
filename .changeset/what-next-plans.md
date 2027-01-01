---
"v1tamins": minor
---

Make `v1-what-next` answer with a plan instead of a single pick: jobs to start now, jobs to queue behind them, the questions only you can answer, and the road to finished.

What changes in use:

- It runs the read-only checks itself before it answers, across the thread, other sessions, Git, PRs, CI and the project's tracker.
- "Go" runs the jobs and stops at something you can review. "Ship" also merges, releases and installs what passes, where the project allows it.
- Each plan adds one bold idea and one strange idea, each with a small first test.
- It asks on a question card only when the app can keep the whole plan in view. Otherwise it ends with a written offer.
- In Claude Code it reads PRs, CI runs and issues through seven read-only `gh` commands without a permission prompt for each.
- When the work ends, it comes back with the results and the next plan.
