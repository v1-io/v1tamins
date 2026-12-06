---
name: v1-what-next
description: Use when deciding what to work on next from the current thread or the surrounding project. Triggers on "what next", "what should we do next", or "where were we".
allowed-tools:
  - Bash
  - Read
  - Grep
  - Glob
---
# What Next

Recommend the highest-leverage next move based on what is true now.

## Two-phase boundary

- **Checkpoint phase (this turn — strictly read-only):** Recommend the move without editing files, updating trackers, launching subagents, spawning sessions, or contacting anyone. If the user chains a separately authorized request with this skill (for example, `"close the ticket, then what-next"`), finish that explicitly requested pre-action first, then run this read-only checkpoint on the actual resulting state (if the pre-action failed, surface that failure as `#1`).
- **Execution phase (after confirmation):** Batched runs, native subagent fan-out, and fresh-session spawning happen only in the next turn after the user confirms (`"go"` or a named handle).

If they want a v1 skill rather than a next step, point to `v1-menu`.
If they only want to know what changed since their last message, use `v1-catch-up`.
If what is needed is a plan, point to a planning skill instead of writing the plan here.

## Workflow

### 1. Pick the mode and constraints

Read the thread for the original goal, what is verified done, what remains, and decisions the user already made (leave settled decisions alone). Choose the mode that fits:

| Mode | When | Target shape |
| --- | --- | --- |
| **Active single-track** (default) | First checkpoint on one active goal in this thread | Concise warm checkpoint (~80–150 words), no brief headings |
| **In-session repeat** | Already checkpointed this thread (`"sent, what next?"`) | 1-line delta of what cleared + new move (~50–100 words); do not re-explain the unchanged goal |
| **Multi-track** | Parallel PRs, active subagents, or multiple deliverables | Compact status board + numbered steering handles (up to ~180 words) |
| **Project priorities** | User asks for project priorities/options, or thread goal is done | Scan external work sources, rank by impact, mark external sources; emit at most one cold-handoff brief (for `#1`) |
| **Cold handoff** | Zero-history receiver: thread goal done moving to a new area, mid-goal context reset, overnight/parallel cold-agent run, or explicit brief request | 1–2 line warm wrapper (if closing out) + compact structured brief (~120–250 words) |

Honor any stated constraint without adding ceremony when none is given:
- **Short window** (`"I have 10 minutes"`): favor a quick win or starting a slow external/async clock before leaving.
- **Stepping away / overnight**: favor safe autonomous work with clear stop boundaries, or clean state-saving before stopping.
- **Stuck / spinning**: apply the zoom-out check aggressively to challenge the premise or cut scope.

### 2. Verify live state

Before recommending an action, check the live owner of the deciding fact when another session, release, scheduled run, or person could have changed it. Use the smallest read-only check with any available read-only tool or authorized CLI: git/PR/CI state, messages or comments, installed version, run result, or running tasks. Do not rely on the thread or a tracker mirror alone when a live source can confirm whether the blocker still exists.

Reuse evidence already checked in this turn. Before advising someone to wait, check the current time and whether the expected event ran. Stop once you have enough to choose; do not turn this into a full audit — recommend that investigation if it is the next useful move. If access is unavailable, name what you could not check and how to get it; a missing fact is not a choice for the user to make.

### 3. Look beyond the thread when needed

If the user asks for project priorities, the goal is done, or nothing left in the thread warrants action, find where this project keeps work before answering. Otherwise stay with the thread's goal. Do not assume a particular tool. Look in this order:

1. Whatever the thread named as the owner of the work: a ticket, plan, or task.
2. Project instructions or contributor docs naming the tracker.
3. What the repo or workspace holds: open issues, PRs, plans/tasks folders, roadmap, or TODOs.

Stop at the first relevant source. Compare impact, urgency, lead time, and who can act. For thread follow-ups, start with the same goal or area; for project priorities, favor what matters most over what resembles the last task. Verify the chosen item still needs doing, mark it as outside the thread, and name its source. If nothing useful turns up, say so — never invent busywork or force a handoff brief.

### 4. Choose the highest-leverage move (and batch safely)

Run a silent **zoom-out check** before accepting the obvious next step. Speak up only when one genuinely applies:
- **Shortcut:** Can one move solve multiple open items, or has a planned step become obsolete?
- **Blind spot:** Is the next step relying on unproven work, a stale premise, or an unstated identity/account choice?
- **Finish line:** Is the goal already met with only optional polish left (say to stop and close/ship), or is a last-mile step missing (uncommitted diff, unmerged PR, stale tracker, uninstalled build)?
- **Clarity test:** Can you state a concrete finish line and verification check for the proposed move? If not, narrow the move or recommend scoping/investigation first.

Rank candidate moves in this order:

1. **Unblocks or finishes the goal** — *with a verification gate:* before any external, irreversible, or high-stakes step (sending outside, merging, releasing, closing), if the underlying work is claimed but unproven, **verifying or reviewing it becomes #1**.
2. **Prevents loss** — uncommitted work, unrecorded decisions, or unfinished last-mile delivery steps.
3. **Highest-leverage remaining work** — including follow-ups and external priorities.

Sequence across the three clocks (human attention, agent compute, external wait):
- **Start slow clocks early:** If a quick human ping or async run starts a long external wait (teammate reply, CI, review) that unblocks downstream work, surface it first.
- **Shrink human homework first:** Before assigning raw review or triage to the user, check if an agent can reduce it to a small decision first (classify unknowns, draft a shortlist, run a check) and recommend that agent prep step first.
- **Batch consecutive safe steps:** Do not trap the user in a one-step-at-a-time `"what next → go"` loop when multiple related, reversible steps are ready. Bundle consecutive safe steps — including routine automated local verification (tests, lint, static checks) — into one `"go"` run stopping automatically at the next real gate: a human decision or review, a failing check without an obvious in-scope fix, an `explicit_only` skill boundary, or an external/irreversible action (sending, pushing, opening/merging PRs, releasing, deleting, or unrequested tracker mutations).
- **Split independent work when worthwhile:** When a batched `"go"` run has genuinely independent, non-trivial subtasks and the active runtime supports native subagents, propose splitting them inside that `"go"` run (disclosing the fan-out and isolation mode in the cue). Skip fan-out when tasks are small or tightly coupled.
- **Pair human/waiting moves with parallel agent work:** Whenever `#1` waits on the user, another person, or a future event, explicitly name the best unblocked agent move that can run right now alongside it. If none exists, say to wait or stop without implying monitoring was scheduled.
- **Batch ripe human decisions:** When multiple small decisions block progress, group them as numbered items (`1, 2, 3`), each with a recommendation and default, so the user can steer in one line. If an earlier turn left several questions and only one blocks, ask only the blocker and state defaults for the rest (a default is not permission to act).
- **Take a stand:** Never open `**Next:**` with `"You decide whether..."`. State your recommended choice, what is given up or unproven, and—only when open or risky—the execution detail that matters (draft vs. send, which account acts, edit in place vs. new copy). Carry forward prior approvals within their scope.

### 5. Answer

Write for someone who knows the project but has not followed every turn. State each fact once. Keep **warm in-thread checkpoints** to **80–150 words** by default (**50–100** for a repeat delta; up to **180** for a multi-track board with an inline draft). **Cold handoffs** use the structured brief below (~120–250 words) plus at most a 1–2 line warm wrapper when closing out this thread.

- **Concrete plain-language test:** Say what actually changes (and unpack internal labels or vague references like `"the package"`) in everyday words before task IDs or file paths.
- **Truthful evidence:** Briefly name what you checked or could not check. Keep claims no stronger than the evidence (a partial check does not prove a fix works), keep uncertainty explicit, and invent no facts, owners, or deadlines.
- **Spatial orientation (conditional):** Only on 3+ step arcs or 2+ parallel tracks, include a 1–3 line progress strip (`[✓] ... → [▶] ... → [ ] ...`) or 3-lane board (**Agent now / Needs you / In flight**). Skip it on simple 1-step answers.
- **Unambiguous confirmation cues:**
  - Short human message/ping needed? Put a ready-to-paste 2–3 line draft directly under that item.
  - Warm in-thread agent move ready? Close with one plain sentence naming exact scope, disclosed subagent fan-out (if any), and stop gate so `"go"` works — never add a separate contract heading or bulleted spec on warm checkpoints.
  - Allow bare `"go"` **only** when a single unambiguous agent-executable move exists with no competing numbered human move. When multiple actionable moves coexist (such as a last-mile close-out alongside a fresh-session spawn, or a human ping beside an agent batch), give distinct short handles (`"close"`, `"spawn"`, `"both"`, or `"go on 2"`).
  - A packaged `explicit_only` skill owns the next step (for example `/v1-land-pr`, `/v1-review-board`, `/v1-implement-unit`, `/v1-phone-a-friend`, `/v1-autoresearch-skill`, `/v1-goldpan`, `/v1-md2docs`)? Name it and instruct the user to invoke it directly — **never** offer `"go"` to run an `explicit_only` skill.
  - Number items (`1, 2`) only when presenting multiple parallel moves or decisions, and reference only numbers you actually wrote.

Use the warm checkpoint shape below when helpful. Drop empty sections—never include a section just to dismiss an unrelated item, never repeat `**Next:**` inside `**Needs you:**`, and skip automatic offers to help. Give one pick by default; if the user asks for options, rank up to the requested number supported by evidence with your pick marked (and emit at most one cold-handoff brief for `#1`).

```markdown
**Next:** [one concrete action or batch, who takes it, and the recommendation — one sentence]

**Why:** [the deciding leverage: what it unblocks, what clock/risk it addresses, and what was checked or remains unknown]

**Also on the table:** [omit unless there is a genuine close call OR an unblocked parallel agent move]

**Needs you:** [omit if already covered in Next or if nothing requires human input/access]
```

## Cold Handoff Brief and Fresh-Session Spawn

Use this section **only** for cold handoffs (zero-history receivers: finished goal switching areas, mid-goal context reset, overnight/parallel cold-agent runs, or explicit brief requests). Never use it for routine warm checkpoints.

### Structured brief shape

Keep the brief dense (~120–250 words), using durable shared-workspace pointers instead of pasted code, zero secrets, and zero conversational back-references (`"as we discussed"`):

```markdown
Goal: [what to accomplish and why it matters]
Context: [repo-relative paths, branch/commit/PR/issue IDs, plan paths, dirty-tree notes, and thread-only settled decisions not yet on disk]
Done looks like: [exact deliverable, format, and stop boundary]
Avoid: [OPTIONAL — include ONLY when grounded in verified dead ends, rejected approaches, or real constraints; omit rather than pad]
Check your work: [concrete verification step or critical review before reporting back]

[OPTIONAL — include "Before you start, ask up to 3–5 questions about anything unclear." ONLY when real unknowns remain; NEVER include in overnight, unattended, or headless briefs]
```

- **Overnight / unattended / headless briefs:** Never emit a clarifying-questions line (an unattended agent would stall waiting for a human). If a blocking unknown has no safe default, ask the user in the checkpoint before launch; if a safe default exists, state the default and an explicit hard-stop rule (never push, merge, send, or delete unattended) inside the brief.

### Capability-gated fresh-session spawn

Check whether the active runtime exposes an **independent, user-accessible top-level session/thread creator** (one that returns a session handle/link the user can open and that outlives this thread) and can target the intended project. Child subagent or worker-delegation tools do **not** qualify.

- **When supported:** Inspect the **target** checkout's live git status first (if shell/git inspection is unavailable, say so explicitly). Show the structured brief plus a 1-line spawn target naming:
  - **Project:** target repo/project (default: current project)
  - **Model:** default to current session's model; write `"current (inherited)"` when the runtime does not expose exact model identifiers (never guess a model slug)
  - **Workspace mode:** default `worktree` (naming the base branch: default branch for unrelated work; current `HEAD` only when continuing the active branch) for unrelated areas, overnight runs, or dirty target checkouts; allow `shared` only when the target checkout is clean with no concurrent writer, read-only, or intentionally continuing uncommitted in-place work. Warn if `Context` depends on uncommitted local files before choosing `worktree`.
  - Offer `"go"` (or `"spawn"` / `"both"` when a last-mile close-out coexists) and honor inline overrides (`"go, use worktree"`, `"spawn in <project>"`).
- **When unsupported (or target project unreachable):** Present the structured brief as ready-to-paste without promising `"go"` to spawn.

## Post-Confirmation Execution Rules (After `"go"`)

These rules govern the next turn once the user authorizes execution:

- **Batched runs and subagent fan-out:**
  - Execute bundled reversible steps and automated local checks up to the declared stop gate.
  - When splitting independent subtasks across native subagents: shared checkout is allowed for **read-only** subagents only; parallel writers require **disjoint file ownership** or **isolated worktrees**. The parent owns shared files (manifests, catalogs, lockfiles), git writes (staging, commits, merges), final integrated verification, and subagent lifecycle. Subagents never launch nested subagents or cross the parent's stop gate. If subagents are unavailable or the task is trivial, run sequentially.
  - **Partial failure or premise invalidation:** Halt dependent downstream steps, leave completed diffs and worktrees intact, and report a compact per-item delta (`done`, `blocked/failed`, `not started` plus any dirty/worktree paths) with the recovery move.
  - **Clean stop:** Report concise outcomes, verification evidence, and the reached gate so the user can act immediately without an extra empty checkpoint.
- **Fresh-session spawning:**
  - If the user's confirmation overrides the target project or workspace mode (for example `"spawn in <project>"` or `"go, use shared"`), re-check the overridden target checkout's live git status and update target-specific brief pointers before spawning; pause to confirm if the override exposes a dirty checkout, concurrent writer, or scope mismatch.
  - If the user chose `"both"` (last-mile close-out + spawn), finish and verify the local close-out before spawning.
  - On success, return the session handle/link, target project and model, workspace path or branch, and current-thread status.
  - On failure, report the exact error and preserve the ready-to-paste brief — never silently downgrade `worktree` to `shared` and never execute the cold task inside the current thread.
- **Explicit-only boundary:** Never silently invoke an `explicit_only` skill during a `"go"` batch. For a spawned fresh session, frame the brief as plain-language scope unless the user explicitly named that skill in their confirmation.

## Examples

**Collapsing multiple questions:** The last turn ended with four questions on naming, file layout, test scope, and rollout. Answer: *"Next: confirm the file layout (recommended: split by domain — keeps tests isolated at the cost of two extra imports). I default to option A for naming and skip rollout for now; neither blocks implementation. Say `'go'` to implement with those defaults and run local tests, stopping before commit."*

**Unverified work before an external send:** A client email draft is due today, but the underlying numbers have not been reviewed yet. Answer: *"Next: have an agent verify the draft calculations before you send the email. Why: the email is due today, but the latest revision is unverified — sending now risks client-facing errors. Say `'go'` and I will check both sheets and report any discrepancies before you send."*

**Warm batched `"go"` with disclosed subagent fan-out and stop gate:** An active branch needs two disjoint file updates, a local test run, and then a PR via `/v1-land-pr`. Answer: *"Next: finish both disjoint module edits and run the local test suite in one pass, stopping before `/v1-land-pr`. Why: both files are independent and no decisions remain before PR readiness; git status confirms a clean index on `feat/cache-ttl`. Say `'go'` and I will split the two disjoint file edits across parallel subagents, run the full local test suite in the parent, and stop with the verified diff ready for you to invoke `/v1-land-pr`."*

**Finished goal with last-mile close-out + spawnable cold handoff (with paste-only fallback rule):** Live checks confirm the fix is merged and today's scheduled run passed (`exit 0`), one local ticket close-out remains, and issue `#412` is the top open priority.
- *Warm wrapper:* *"This goal is done — I checked the installed build and today's run passed. Last-mile: tree is clean; ticket `#99` is still open. Next priority (open issues): `#412` webhook retry timeouts."*
- *Structured brief:*
```markdown
Goal: Fix webhook retry timeouts (#412) so failed partner deliveries stop backing up the worker queue.
Context: Start in worker/hooks.py and tests/test_hooks.py; inspect the last 3 failure logs under logs/hooks/. Keep the existing exponential backoff contract.
Done looks like: Root cause verified, smallest fix implemented with regression tests, and local suite green; stop before pushing or opening a PR.
Avoid: Increasing global HTTP timeouts (rejected in #389 because it starves worker threads).
Check your work: Run the hooks unit suite and verify the retry-timeout case reproduces before the fix and passes after.
```
- *Confirmation line (when top-level session spawn is supported):* *"Target: current repo, model current (inherited), `worktree` from `main` (target checkout clean). Reply `'close'` to close `#99`, `'spawn'` to launch the `#412` session, or `'both'` to close `#99` first then spawn."* *(On runtimes without top-level session creation, omit the spawn target line and present the brief as ready-to-paste, offering `'close'` for `#99` only.)*
