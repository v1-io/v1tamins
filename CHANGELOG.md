# v1tamins

## 0.31.0

### Minor Changes

- 85f70a5: Remove 5 skills: v1-html-it, v1-prd, v1-review-board, v1-canon2skill and v1-menu. Rewrite v1-refine, v1-address-review, v1-deep-research and v1-interview-me, and update v1-land-pr, v1-phone-a-friend, v1-taste-buds, v1-skilling-it, v1-reviewing-data-graphics and v1-explainer-video.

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

## 0.30.0

### Minor Changes

- 1b1d3ab: `v1-what-next` now offers "close" when a thread's goal is met. It saves what exists only in the thread, such as a decision, a result or a date to check back, then settles or archives the thread if your app can.

## 0.29.0

### Minor Changes

- 33c82d4: Make `v1-what-next` answer with a plan instead of a single pick: jobs to start now, jobs to queue behind them, the questions only you can answer, and the road to finished.

  What changes in use:

  - It runs the read-only checks itself before it answers, across the thread, other sessions, Git, PRs, CI and the project's tracker.
  - "Go" runs the jobs and stops at something you can review. "Ship" also merges, releases and installs what passes, where the project allows it.
  - Each plan adds one bold idea and one strange idea, each with a small first test.
  - It asks on a question card whenever the app can keep the whole plan in view. Otherwise it ends with a written offer.
  - In Claude Code it reads PRs, CI runs and issues through seven read-only `gh` commands without a permission prompt for each.
  - When the work ends, it comes back with the results and the next plan.

## 0.28.0

### Minor Changes

- 95351e1: Remove 4 skills: v1-prompt-engineering, v1-shared-language, v1-autoresearch-skill and v1-prove-work. Record browser behavior with your host's own browser tools. v1-interview-me now keeps the running glossary itself when you ask for one.
- fd9d44b: Remove 13 skills: v1-fix-tests, v1-write-tests, v1-e2e-testing, v1-docs-freshness, v1-stickify, v1-goldpan, v1-strategy-review, v1-diagnosing-constraints, v1-designing-habit-systems, v1-testing-prototypes, v1-learning-from-customers, v1-md2docs and v1-implement-unit. Ask for test repair, new tests or a docs update directly, and use v1-debug when a failure's cause is unclear. v1-interview-me now tests demand and finds a process bottleneck itself.
- e3380a4: Rewrite 8 skills to be much shorter: v1-what-next, v1-debug, v1-deep-review, v1-pr-description, v1-refine, v1-canon2skill, v1-phone-a-friend and v1-review-board.

  What changes in use:

  - v1-phone-a-friend asks one peer through a single read-only helper. Naming the peer now approves the run. Letting a peer edit files, saved profiles and browser automation are gone. For a model you can only reach in a browser, it writes a prompt for you to paste.
  - v1-review-board uses two reviewers by default and stops at the checked list of findings. Its modes for applying fixes and pushing are gone.
  - v1-refine no longer launches another model for hindsight rewrites.
  - v1-canon2skill no longer bundles a macOS OCR script. It reads scanned pages as images or uses an OCR tool you have.
  - v1-pr-description uses plain `gh` and `git` commands instead of a bundled script.

## 0.27.3

### Patch Changes

- 21c8bad: Taste Buds reuses design rules across screens, compares working variants even for a delegated pick, and checks whether people can find and use controls as content grows.

## 0.27.2

### Patch Changes

- 5e1e8b6: Draft the full narration before storyboarding an explainer video and check that listeners can follow it across scene changes.

## 0.27.1

### Patch Changes

- 6d6d586: Clarify proposed fixes, approval scope and reopen conditions in v1-debug. Adapt v1-taste-buds typography to narrow layouts, resolve token conflicts before building and distinguish delegated picks from provisional previews.
- 6d6d586: Restore plugin inventory on Python 3.9 and read-only helper resolution on Bash 3.2. Reject linked scripts directories and report damaged helper dependencies consistently. Recognize punctuation after plugin script references and the OpenAI products policy key.

## 0.27.0

### Minor Changes

- 5538b58: Deep Review and Review Board now use Skilling It for individual Agent Skill changes and Bigxtha Plugin for packaging and cross-skill changes. Both apply when a change spans those boundaries.
- 5538b58: Skilling It and Bigxtha Plugin now trace consumer outcomes, separate host and project checks, and test instruction reductions against required outputs and permissions. The inventory labels estimates and detects fenced plugin script calls.

  Two helper contracts changed. Call the resolver from the intended package because it no longer searches other copies. Keep the sibling Skilling It parser with the inventory and metadata helpers. For `skill_ops.py upsert-metadata`, pass the complete `digests` from `inspect` as `expected_digests`, including a null entry for an absent adapter. This also applies to dry runs.

## 0.26.0

### Minor Changes

- 8ffd1cc: v1-catch-up: each decision now explains itself and shows the options side by side; the 150-word target no longer cuts the context a decision needs.

## 0.25.0

### Minor Changes

- d046c97: v1-reviewing-usability: the report now lists every path the review covered, its entry point, whether it reached its true end state, and which branches were walked, beside the action-cycle table.

## 0.24.0

### Minor Changes

- 641bf7c: Add a fresh-eyes walk-through to `v1-reviewing-usability` and hand new screens and flows to it from `v1-taste-buds`:

  - `v1-reviewing-usability`: find users in project documents, map each path to its true end state before walking, operate the surface rather than only viewing it, repeat frequent tasks three times to expose repeat-use friction, and add a fresh-eyes mode with a fixed handoff (open, user, goal, touched paths; never the brief or code). The taxonomy gains re-entry and long-text failures.
  - `v1-taste-buds`: send new screens and flows to a fresh subagent running that mode (declares `peer_launch`), and end reports on new screens or flows with two or three tasks for the person to try.

## 0.23.0

### Minor Changes

- 46deb5a: Tighten `v1-taste-buds` against common AI-generated UI faults:

  - Run an element-and-string purpose check on every change, not only new looks, and complete the primary task in the rendered UI on Do surfaces.
  - Add floor rules for copy that leaks the brief or build, status badges on unchanging states, scroll hijacking, and a single icon set.
  - Update the dated default-looks list with typefaces, fake status badges, background blobs, card tabs, and the warm single-hue palette, plus the causes behind them and a rule that the replacement comes from the subject.
  - Prefer space and type over boxes on slides.

## 0.22.0

### Minor Changes

- 080593c: Upgrade `v1-what-next` with self-contained checkpoint offers, structured cold-handoff briefs, capability-gated fresh-session launches, and batched/parallel `"go"` runs:

  - Simplify mode selection to two orthogonal questions (where to look: current thread vs. project backlog; who executes: this session, a fresh session, or the user) and move cold-handoff templates, launch preflight, and examples into conditional `references/cold-handoff.md` so routine warm checkpoints stay lean.
  - Make the visible Turn 1 offer carry the execution contract for Turn 2 (`"go"` or named handles) without assuming the skill stays loaded across turns, and require re-verifying target checkout state, base branch, and required inputs before every launch.
  - Batch consecutive safe in-thread steps and local checks into one `"go"` pass with one clear worker-isolation rule (shared checkout for read-only workers; isolated worktrees for parallel writers when supported, otherwise sequential edits), strict stop gates before human review, external writes, or `explicit_only` skills, and idempotent/readback recovery for lost launch replies.
  - Apply the same readiness gate to direct launches and manual paste (holding overnight/unattended briefs until blocking unknowns are resolved), update `v1-menu` and `README.md`, narrow `allowed-tools` to `Read`/`Grep`/`Glob` (removing blanket `Bash` pre-approval), and declare `selective_implicit` with `peer_launch` and `external_write` side effects in `agents/openai.yaml`.

## 0.21.0

### Minor Changes

- 9384fdb: Extend Code over Prose to deterministic generation, mutation, and read-write parity across `v1-bigxtha-plugin` and `v1-skilling-it`, and ship matching executable tooling:

  - `v1-bigxtha-plugin`: expand `references/architecture.md` to a four-bucket Code over Prose table covering deterministic generation and mutation, add **Read-write parity** ("validator without writer") and **Write-path contract** rules, tighten fresh-agent failure signals in `composition-and-change.md` and `ablation-eval.md`, and bundle a read-only `scripts/plugin_inventory.py` CLI (`--describe-schema`, load-tier byte counts, shared-consumer map, and static read-write parity signals) with offline tests (`scripts/test-plugin-inventory.py`).
  - `v1-skilling-it`: introduce the Code over Prose authoring principle directly in `SKILL.md`, align `references/executable-resources.md` and `references/evaluation-and-review.md` around read-write parity and write-path ergonomics, and bundle `scripts/skill_ops.py` (`inspect`, `init`, `upsert-metadata`, `--describe-schema`, inline JSON / `stdin` / file payloads, `--dry-run`, idempotent upserts, optimistic concurrency via `expected_digests`, paired cross-host posture sync, and atomic writes) with offline tests (`scripts/test-skill-ops.py`).

## 0.20.0

### Minor Changes

- 1c53c82: Shift `v1-bigxtha-plugin`, `v1-skilling-it`, `v1-address-review`, and `v1-land-pr` toward executable code, types, linters, and tests over unstructured prose:

  - `v1-bigxtha-plugin`: add code-over-prose classification, enforce-first/prune-second rules, load-tier byte auditing (`always-loaded` vs. `on-demand`), and a conditional `references/ablation-eval.md` protocol for blinded A/B/C ablation testing with guardrails against deleting untested on-demand skills.
  - `v1-skilling-it`: bundle a stdlib-only portable skill linter (`scripts/lint_skill.py` with `--describe-schema`, portable/Anthropic/OpenAI validation, link/symlink containment, and posture parity checks) with offline unit tests (`scripts/test-lint-skill.py`), and prune duplicated mechanical format checklists from `agent-skills-protocol.md`, `host-anthropic.md`, and `host-openai.md`.
  - `v1-address-review` and `v1-land-pr`: bundle a stdlib-only fail-closed PR review operations and readiness CLI (`scripts/pr-review-ops.py` with `describe-schema`, `reply`, `resolve-thread`, `react`, and `audit-ready [--mark-ready]`) with offline unit tests (`scripts/test-pr-review-ops.py`), and replace raw `gh api` mutation snippets and manual readiness audit pseudocode with executable commands.

## 0.19.0

### Minor Changes

- 6a3811f: Add `v1-taste-buds` to design, restyle, and critique what people see: UI, pages, components, slides, and diagrams. It reads the existing design first, offers on-screen variants and optional brand directions when the look is open, and helps choose what leads on a page. It uses supplied or generated imagery where it serves the design, checks the rendered page at shipping sizes, and records approved decisions in the project's design document.

## 0.18.3

### Patch Changes

- 1217c57: Tighten the `v1-debug` Diagnosis Brief structure with per-field word budgets so single-origin diagnoses stay within the 220-word cap without dropping required causal evidence, approval scope, or reopen signals.

## 0.18.2

### Patch Changes

- 3a48c0e: Help Skin Suit unpack dense wording and preserve the facts behind a request. Add a first-read comprehension check to its evaluation.

## 0.18.1

### Patch Changes

- 678b328: Remove the v1-changelog skill. Projects can maintain release notes using their own release conventions.

## 0.18.0

### Minor Changes

- 5591687: Default to a concise Diagnosis Brief in `v1-debug` when the investigation proves a single origin. Keep the full Debug Summary for multi-factor, unresolved, or high-severity cases. Check for and remove obsolete workarounds when applying an authorized root fix.
- b7f925b: Add a compact, head-pinned GitHub review ledger and batch triage across named or open pull requests in `v1-address-review`.
- 00ce132: Refocus `v1-skin-suit` on plain-language rewrites with concrete asks and
  pasteable outbound drafts. Use author examples only when explicitly supplied or
  when the request points to a style guide.
- c0d7af4: Add Pre-flight alignment to `v1-interview-me`. Review the existing work, settle consequential decisions in one numbered batch, and pass an Alignment Contract to implementation or worker dispatch.
- 09d51e4: Add `v1-figure-it-out` to investigate ambiguous requests, verify the deciding facts, and prepare a reply or concrete next move.
- 8750b60: Add `v1-catch-up` for visual session recaps under 150 words. Check live outcomes and surface decisions that need the user.
- cdc849a: Expand `v1-bare-bones` beyond plans to cut oversized diffs, branches, PRs, skills, prompts, and architectures to their smallest useful scope. Lead with a Cut Scorecard and Scope Ledger, propose cuts by default, and keep code quality passes, deslop, and hindsight rewrites with `v1-refine`.
- 97db1b1: Rebuild `v1-pr-description` around a visual summary, before-and-after evidence, and merge danger. Resolve pull requests against their base repository and stop when the checkout cannot verify the requested diff.

  Use `v1-land-pr` to open a draft or take a pull request through CI to review readiness. Use `v1-prove-work` for browser evidence with explicit capture confirmation. Retire the separate PR creation and walkthrough skills. Standalone interactive walkthroughs remain available through `v1-html-it`.

## 0.17.0

### Minor Changes

- 77c10c1: Upgrade `v1-what-next` from a linear next-step picker into a chief-of-staff checkpoint: add four operating modes (cold, repeat delta, multi-track, project priorities) with time/energy constraint handling, promote verification before irreversible actions, sequence across human/agent/external clocks with parallel agent moves and agent-prep-first triage, check live sources of truth, add conditional spatial progress strips, zoom-out/last-mile checks, ready-to-fire inline drafts and Go-contracts, and fresh-session handoff prompts.

### Patch Changes

- 9e20d59: Read Codex peer answers from nested `item.completed` agent messages, so a successful Codex peer resolves to `complete` instead of `empty_output`. Reasoning and tool items still do not count as an answer.

## 0.16.0

### Minor Changes

- 0b70174: Interview users by default before planning an explainer video, with a "just make it" option in every round and storyboard review before production. Resolve each production choice from the request, then standing preferences, then generic fallbacks. Ask whether the video should follow brand assets, help find them from guides, design files, websites, folders, or examples to imitate, and apply them without inventing missing brand details. Let other skills run `v1-interview-me` for their own choices. Scripted or headless callers that expect a finished video without questions must now say "just make it" or ask for no questions.

## 0.15.3

### Patch Changes

- 6d4b072: Require upstream hypotheses, reporter-shaped reproductions, and shared-logic coverage before debugging fixes. Add explicit mitigation ownership, evidence-gap exits, and a synthetic worked example.

## 0.15.2

### Patch Changes

- 5bf5d2e: Preserve server-wrapper cancellation status when a macOS process group briefly rejects signals while exiting, as exposed by Python 3.15 event-driven waits. Confirm group disappearance before treating a permission error as completed cleanup; retain real permission failures and force-stop TERM-ignoring descendants.

  Continue cleaning up every owned command/server group even when another group has a genuine permission failure, then report the original failure.

## 0.15.1

### Patch Changes

- e64c3fd: Make peer read-only observations bounded and truthful, contain run paths, and clean up timed-out probe descendants.

  Bind PR-description diffs to verified repository and revision identities, carry Codex reasoning through its supported configuration transport, and report partial OCR failures honestly. Preserve cumulative landing limits, bound optional refinement workers, and verify walkthrough interactions with the existing HTML quality owner.

  Authenticate owner-held boundary baselines outside peer scratch and fail closed on directory-swap races during manifest traversal.

## 0.15.0

### Minor Changes

- 3dfc721: Add Bigxtha Plugin for designing, auditing, and maintaining skill-plugin architecture, with bounded authoring handoffs and explicit package and runtime evidence.

  Repair architecture-review findings across shared resources and workflows: keep companion guidance inside the package, preserve existing glossary owners and complete review ledgers, check remote ancestry before PR updates, detect content changes in peer repository snapshots, isolate document dependencies, retain full proof duration, and clean up E2E server process groups. Extend static asset checks to references and package containment, and align discovery and contributor guidance with the resulting 42-skill package.

  Complete the follow-up review: handle catchable server cancellation, fail closed on unrepresentable peer pathnames, use canonical peer lifecycle verdicts, make broad-target experiment rollback verifiable, remove ambient converter dependency installs and implicit Mermaid downloads, and reconcile Goldpan options with the configuration policy.

## 0.14.5

### Patch Changes

- 19df70e: Remove packaged routing eval assets and repository-only evaluation and verification tooling. Keep all shipped skills and runtime helpers, with static packaging checks and offline helper tests.

  Keep a focused project-local verification skill and a current project glossary. Align skill-authoring guidance with the reduced verification workflow.

## 0.14.4

### Patch Changes

- 36de080: Remove unbundled skill routes from contributor guidance and validate shared instructions and scripts for undeclared named skills, personal dependencies, and operator-specific home paths while preserving historical records.
- 89670d9: Ground what-next recommendations in current evidence, resolve cheap read-only checks before answering, and make human decisions actionable. Honor project-wide priorities and requested options while preserving the read-only boundary.

  Use plain instructions and explain recommendations for readers who have not followed the thread, with technical detail only when it helps the decision.

## 0.14.3

### Patch Changes

- 249012d: Bind deep reviews to the intended revisions and report incomplete coverage. Audit independently before reconciling existing review discussion, and replace the numeric risk score with separate merge-risk and structural verdicts.

  Keep unpublished local-fix verdicts separate from remote PR-head verdicts, and align both finding templates with their ID, bar, disposition, and confidence requirements.

- b6386bb: Improve v1-skilling-it guidance for diagnosing skipped actions, ordering gates and reference loads, preserving completion contracts, and interpreting structural evidence without universal size thresholds.

## 0.14.2

### Patch Changes

- 7e0de41: Make v1-explainer-video explain at the level of ideas: keep IDs, versions, file names, and exact counts out of narration and frames unless the viewer uses them, and let the story set the length. Require anti-aliased sub-pixel rendering with eased motion and camera moves, a recognizable drawn object in every scene, and optional generated illustrations. Add first-viewer and finished-video checks for jargon, static box-and-line scenes, and attention drops. Draw moving text as cached outlines so letters do not jump under camera motion.

## 0.14.1

### Patch Changes

- 011e448: Make v1-explainer-video resolve the narration provider from the request, user instructions, or local skills before generating speech, and block instead of falling back to an operating-system voice. Replace narrated-slide beats with a before-and-after object test, a one-question scope rule, and a narration-hidden review. Record communication review separately from technical checks, and treat unavailable or waived listening as a disclosed limit rather than a delivery gate.

## 0.14.0

### Minor Changes

- 5971c6d: Add v1-explainer-video for focused narrated animations with provider-neutral speech, visual storyboards, clarity review, and rebuildable deliverables. Distinguish video requests from interactive PR walkthroughs. Add focused handoffs from PR walkthroughs, HTML explainers, research, recorded proof, and PR descriptions without automatically generating or publishing videos. Include a concrete illustrated-process recipe with expressive drawing, subject-specific objects, and restrained dry humor for approachable explanations of queues and handoffs.

## 0.13.2

### Patch Changes

- d6c8e12: Keep Mermaid render attempts isolated and preserve later diagrams after an earlier failure. Honor video frame rate, width, and palette options throughout GIF conversion.
- 0167475: Align PR creation and review-readiness skills with draft PR behavior, configured tracker boundaries, and provider-neutral PRD inputs.
- b9553ea: Tighten routing evidence validation and run offline routing and behavior checks during plugin validation.
- a21e1ac: Prevent completion races and let terminal provider errors override earlier assistant text, distinguish unverified model selections from eligible peers, treat retryable provider error notifications before a completed turn as non-terminal, and give Antigravity optional run-specific logs.

## 0.13.1

### Patch Changes

- 5a16160: Strengthen consequential review findings with evidence of the deciding safety premise, distinguish reported defects from prescribed fixes, permit bounded next-step source checks, and choose smaller PR explanations and HTML outputs. Interactive HTML verification now exercises the page's main job and exported state when applicable.
- 83fcda4: Remove dated prompting patterns from skills (pressure language, word-count targets, repeated rules, networkidle waits, project-specific conventions), add Claude 5 prompt patterns to v1-prompt-engineering, and move autoresearch measurement into a bundled script.

## 0.13.0

### Minor Changes

- 64dae17: Add v1-what-next, a lightweight checkpoint skill that reads the current thread, looks to the project's own work sources when the thread gives no clear next move, and proposes the single best next thing to work on.

### Patch Changes

- 64dae17: Rewrite stiff skill and reference prose so the listed skills read like a person wrote them, without changing routing, gates, or behavior.

## 0.12.0

### Minor Changes

- 37ec3af: Add v1-skin-suit for natural, audience-aware prose that preserves meaning and requested author voice, with research limits and evaluation guidance.

## 0.11.1

### Patch Changes

- f1203b8: Add a typed dispatch boundary so a local wrapper failure that never reached the provider allows one bounded repair of the approved seat, while the no-retry rule after dispatch stays unchanged.
- 989fb98: Parse tab-separated model catalogs, resolve alias-selected models for subscription CLIs without a catalog command, and record the exact launch argument so a selection cannot promise a reasoning level the wrapper cannot send.
- 4c5abd1: Recognize provider terminal envelopes that nest the answer below the result event, so a peer that answered is no longer reported as `empty_output`.
- 78f462b: Require the PR landing workflow to address feedback from every source and resolve completed review threads.
- 993302e: Record and report the full read-only peer boundary, so repository changes, scratch artifacts, and provider state changes stay separate facts and `Files changed: none` is only claimed when it was verified.
- b51afba: Build peer launch commands from tested per-provider adapters instead of prose templates, with typed refusals for wrapper defects found before dispatch.

## 0.11.0

### Minor Changes

- 2fb8759: Make Phone-a-Friend and Review Board OAuth-first with dynamic CLI/model/reasoning selection, remove the obsolete Gemini CLI path in favor of Agy, and gate peer launches behind explicit human selection with typed adapters, bounded discovery, observation-only run supervision, and fail-closed catalog/auth handling.

## 0.10.0

### Minor Changes

- d0c4e59: Add `v1-implement-unit`, an explicit orchestration skill that gates on an adequate plan, runs implementation in a separate resumable thread, cycles fresh review-board ledgers through remediation, and uses `v1-land-pr` to reach a mergeable pull request.
- 0926ee0: Rewrite `v1-pr-walkthrough` around a dated self-contained HTML explanation with Background, Intuition, Code, and interactive Quiz sections. Drop the bundled shell/CSS/JS template and JSON renderer in favor of generating the full page directly.

### Patch Changes

- Reduce always-loaded skill routing descriptions, make invocation posture explicit, and document the compact metadata contract.

## 0.9.0

### Minor Changes

- 516d61e: Corpus judo: merge simplify/deslop/hindsight into v1-refine; decompose walkthrough assets; extract address-review Code Factory adapter; collapse GPT-5.4 pattern twin; shared skill-root resolver; enforce undeclared side_effects; delete activation stubs; default v1-pr review to v1-deep-review.
- d991b89: Expand `v1-debug` into a general causal debugging workflow with a required
  assumption audit, a compact six-step loop, and a single domain appendix for
  feedback loops and corrections. Keep explicit routing boundaries with
  `v1-diagnosing-constraints` and `v1-designing-habit-systems`.

## 0.8.0

### Minor Changes

- c7c7e4f: Add `v1-designing-habit-systems`, an evidence-based skill for designing habit, routine, and cadence systems for a person, team, or process — or diagnosing why an existing one keeps failing — from the primary behavior-change research.
- 3713ab5: Add `v1-pr-walkthrough`, a PR explanation skill that generates a throw-away HTML map of touched files and walks the change in execution order.

  Refine the artifact contract so touched files render as a table, connections render as a visual flowchart, and each walkthrough layer includes a relevant PR snippet.

  Add an accessible, responsive HTML template with a validated JSON renderer so future walkthroughs reuse the audited layout and interactions.

- 6ec5646: Redesign `v1-skilling-it` around an explicit Canonical Source, project and managed ownership choices, and separately gated deployment targets.

  Add a ten-option naming slate for unnamed skills, split portable protocol guidance from OpenAI, Anthropic, and v1tamins conventions, and replace unsafe evaluation and executable-resource examples with bounded, fail-closed guidance.

  Add committed workflow cases and a bounded behavior adapter so routing and loaded-skill behavior are verified as separate contracts.

## 0.7.0

### Minor Changes

- 4ea4de4: Consolidate the skill corpus: merge genuine duplicates and sharpen trigger boundaries without narrowing the toolkit's breadth. No skills retired; no capability lost.

  - **U1 — Prompt engineering:** fold `v1-prompt-engineering-v1tamins` into `v1-prompt-engineering`. GPT-5.5 / OpenAI Responses API / OpenRouter knobs move to `references/gpt-5-5-patterns.md` (loaded from the host-identification step); the Instruction-Value-Gate now references its canonical home in `v1-skilling-it`.
  - **U2 — Code cleanup:** merge `v1-refactor` and `v1-complexity` into `v1-simplify` — one skill covering reuse/quality/efficiency, KISS/DRY/SOLID, and cognitive complexity, with behavior-preservation as a per-pass rule and the union of triggers.
  - **U3 — Review:** fold `v1-code-review` into `v1-deep-review`, now the single in-agent review skill. It reviews any PR (code, docs, config) on both bars — merge risk and structural maintainability — and inherits the GitHub-posting path (`selective_implicit` + `external_write`). The structural rubric moves to `references/structural-review.md` to stay within the 500-line skill limit.

  - **U4 — Trigger sharpening:** narrow `v1-diagnosing-constraints` to non-code throughput bottlenecks (software "diagnose this" yields to `v1-debug`); disambiguate `v1-shared-language` (conversation → `LANGUAGE.md` glossary) from the external domain-modeling skill; make `v1-docs-freshness` defer release-note _generation_ to `v1-changelog`; and flip `v1-menu` to `explicit_only`, the single canonical roster.

  - **U5–U6 — Body-health & DRY (no merges):** dedupe `v1-prove-work`'s repeated `SKILL_DIR` bash and trim `v1-interview-me`'s cross-family posture rows; lift the shared review scaffolding (posture, output format, severity tiers) used by `v1-reviewing-usability` and `v1-reviewing-data-graphics` into one `references/review-skeleton.md`; point `v1-fix-tests` at `v1-write-tests` (mock discipline) and `v1-debug` (flaky handling). The two visual reviewers and `fix-tests`/`write-tests` stay separate.

  Removes `v1-prompt-engineering-v1tamins`, `v1-refactor`, `v1-complexity`, and `v1-code-review` as standalone skills (41 → 37).

### Patch Changes

- c387fae: Fix two skill defects surfaced by the diagnosis-lens sweep:

  - **v1-pr** no longer embeds a `gh pr merge --squash` command in its PR-creation flow (it sat before the review steps — a premature merge). Merging is `v1-land-pr`'s job; `v1-pr` stops at a reviewed, open PR. The attribution tagline still carries into the squash-merge commit automatically.
  - **v1-code-review** now declares its `external_write` side effect (it can post reviews via `gh pr review`) and moves to `selective_implicit` posture, matching its sibling `v1-address-review` and the repo's side-effect convention. Adds the required side-effect routing fixture and updates the trigger inventory.

## 0.6.0

### Minor Changes

- e431c2d: `v1-skilling-it`: add a skill-design diagnosis vocabulary.

  New `references/diagnosis.md` imports named failure modes (no-op, duplication, sediment, sprawl, premature completion), the two loads (context vs cognitive), leading words, and the completion criterion's clarity-vs-demand axes, with a symptom→cure table and the two split tests — so skill reviews name the concept instead of trading taste. `SKILL.md` gains a "Reviewing and Diagnosing Skills" section and leading-word guidance in the description rules, and discloses the Common Patterns block to `references/patterns.md` (528→464 lines). The CI changeset gate is scoped to `plugins/v1tamins/skills/`.

  `validate-plugin.sh` also gains a **sprawl gate** — it fails any `SKILL.md` over 500 lines (all skills currently pass), operationalizing the one objective failure mode across the whole corpus. Dogfooding the lens across all skills surfaced and fixed: two project-specific leftovers in `v1-debug` (`AIDEV-*` notes, FastAPI-specific line — now generalized), a dead copy-pasted guard in `v1-e2e-testing`, and duplicated lines in `v1-refactor` and `v1-canon2skill` (whose own naming example contradicted its gerund rule). Remaining lower-stakes duplication findings are tracked separately.

## 0.5.0

### Minor Changes

- 996ecf7: Refactor the interview skill, adopt changesets for releases, and add an out-of-scope knowledge base.

  - **v1-interview-me** now composes a single interview loop (`references/interview-loop.md`) instead of a ~300-line monolith, attaches a recommended answer to every question, and gains an opt-in with-docs mode that writes resolved glossary terms and gated ADRs during the session. `v1-shared-language` supports inline single-term upserts to back it.
  - **Releases** are now changeset-driven: `npm run version` bumps `package.json`, generates `CHANGELOG.md`, and mirrors the version into both runtime plugin manifests. Validation enforces three-way version parity, and CI requires a changeset for plugin content changes — contributors add a changeset instead of hand-bumping manifests.
  - **`.out-of-scope/`** records rejected skill and design directions with durable reasons so they are not re-proposed.
