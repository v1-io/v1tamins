---
"v1tamins": minor
---

Rewrite 8 skills to be much shorter: v1-what-next, v1-debug, v1-deep-review, v1-pr-description, v1-refine, v1-canon2skill, v1-phone-a-friend and v1-review-board.

What changes in use:

- v1-phone-a-friend asks one peer through a single read-only helper. Naming the peer now approves the run. Letting a peer edit files, saved profiles and browser automation are gone. For a model you can only reach in a browser, it writes a prompt for you to paste.
- v1-review-board uses two reviewers by default and stops at the checked list of findings. Its modes for applying fixes and pushing are gone.
- v1-refine no longer launches another model for hindsight rewrites.
- v1-canon2skill no longer bundles a macOS OCR script. It reads scanned pages as images or uses an OCR tool you have.
- v1-pr-description uses plain `gh` and `git` commands instead of a bundled script.
