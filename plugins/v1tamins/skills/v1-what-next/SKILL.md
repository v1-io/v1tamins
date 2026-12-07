---
name: v1-what-next
description: Use when deciding what to work on next from the current thread or the surrounding project. Triggers on "what next", "what should we do next", or "where were we".
allowed-tools:
  - Read
  - Grep
  - Glob
---
# What Next

Recommend the highest-leverage next move based on what is true now.

## Two-phase boundary and self-contained offers

- **Checkpoint turn (strictly read-only):** Recommend the move without editing files, updating trackers, launching subagents, spawning sessions, or contacting anyone. If the user chains a separately authorized request with this skill (for example, `"close the ticket, then what-next"`), run that explicitly requested pre-action through its normal owner first, then run this read-only checkpoint on the actual resulting state (if the pre-action failed, surface that failure as `#1`).
- **Make the visible offer carry Turn 2:** Do not rely on this skill remaining loaded when the user replies `"go"` — tool grants expire across turns, compaction can drop skill text, and some runtimes select skills per turn. State every load-bearing execution detail directly in the visible checkpoint offer (exact scope, worker isolation mode, target/workspace/base when launching, local file edit vs. remote tracker write, and the stop gate). Bind `"go"` or a named handle to the latest outstanding offer; if that offer cannot be recovered cleanly, restate it before acting.

If they want a v1 skill rather than a next step, point to `v1-menu`.
If they only want to know what changed since their last message, use `v1-catch-up`.
If what is needed is a plan, point to a planning skill instead of writing the plan here.

## Workflow

### 1. Choose scope and execution owner

Answer two independent questions from the thread (original goal, verified done, what remains, and settled decisions — leave settled decisions alone):

1. **Where to look:**
   - **Current thread (default):** Stay with the thread's active goal.
   - **Project backlog:** When the user asks for project priorities or options, the thread's goal is done, or nothing left in the thread warrants action, look beyond the thread (step 3).
2. **Who executes next:**
   - **This session (warm checkpoint):** Default concise reply — **80–150 words** (**50–100** for a repeat delta of what cleared; up to **180** for a multi-track board with an inline draft), with no brief headings.
   - **A fresh session or cold agent (cold handoff):** For zero-history receivers (finished goal moving to a new area, mid-goal context reset, overnight/unattended or parallel cold-agent run, or explicit brief request), **read [references/cold-handoff.md](references/cold-handoff.md) before drafting** and follow its brief shape, readiness gate, and launch rules. Emit at most one cold-handoff brief (for `#1`) when presenting ranked options.
   - **The user (human move or `explicit_only` skill):** State the recommendation clearly, add a ready-to-paste 2–3 line draft for short messages, or give the host's direct invocation for an `explicit_only` skill; pair with an unblocked parallel agent move when one exists.

Honor any stated constraint without adding ceremony when none is given:
- **Short window** (`"I have 10 minutes"`): favor a quick win or starting a slow external/async clock before leaving.
- **Stepping away / overnight**: favor safe autonomous work with clear stop boundaries (load [references/cold-handoff.md](references/cold-handoff.md)), or clean state-saving before stopping.
- **Stuck / spinning**: apply the zoom-out check aggressively to challenge the premise or cut scope.

### 2. Verify live state

Before recommending an action, check the live owner of the deciding fact when another session, release, scheduled run, or person could have changed it. Use the smallest read-only check with any available read-only tool or authorized read-only CLI command: git/PR/CI state, messages or comments, installed version, run result, or running tasks. Do not rely on the thread or a tracker mirror alone when a live source can confirm whether the blocker still exists.

Reuse evidence already checked in this turn. Before advising someone to wait, check the current time and whether the expected event ran. Stop once you have enough to choose; do not turn this into a full audit — recommend that investigation if it is the next useful move. If access is unavailable, name what you could not check and how to get it; a missing fact is not a choice for the user to make.

### 3. Look beyond the thread when needed

When looking at the project backlog, find where this project keeps work before answering. Do not assume a particular tool. Look in this order:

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
- **Batch consecutive safe steps:** Do not trap the user in a one-step-at-a-time `"what next → go"` loop when multiple related, reversible steps are ready. Bundle consecutive safe steps — including routine automated local verification (tests, lint, static checks) — into one `"go"` pass stopping automatically before the next real gate: a human decision or review, a failing check without an obvious in-scope fix, an `explicit_only` skill boundary (check the chosen skill's posture), or an external/irreversible action (sending, pushing, opening/merging PRs, releasing, deleting, or unrequested tracker writes).
- **One parallel-worker isolation rule:** Split genuinely independent, non-trivial subtasks across native subagents only when worthwhile and explicitly stated in the offer: **shared checkout is for read-only workers only; parallel writers require isolated worktrees when the host supports them, otherwise run edits sequentially.** The parent owns integration, shared files (manifests, catalogs, lockfiles), git writes, and final verification; workers never spawn nested workers or cross the stop gate. On partial failure or premise invalidation, halt dependent steps, keep finished diffs and worktrees intact, and report a compact per-item delta (`done`, `blocked/failed`, `not started`) plus the recovery move.
- **Pair human/waiting moves with parallel agent work:** Whenever `#1` waits on the user, another person, or a future event, explicitly name the best unblocked agent move that can run right now alongside it. If none exists, say to wait or stop without implying monitoring was scheduled.
- **Batch ripe human decisions:** When multiple small decisions block progress, group them as numbered items (`1, 2, 3`), each with a recommendation and default, so the user can steer in one line. If an earlier turn left several questions and only one blocks, ask only the blocker and state defaults for the rest (a default is not permission to act).
- **Take a stand:** Never open `**Next:**` with `"You decide whether..."`. State your recommended choice, what is given up or unproven, and—only when open or risky—the execution detail that matters (draft vs. send, which account acts, local edit vs. remote write). Carry forward prior approvals within their scope.

### 5. Answer

Write for someone who knows the project but has not followed every turn. State each fact once. Keep warm checkpoints concise (**80–150 words**; **50–100** repeat delta; up to **180** multi-track board). For cold handoffs, follow [references/cold-handoff.md](references/cold-handoff.md).

- **Concrete plain-language test:** Say what actually changes (and unpack internal labels or vague references like `"the package"`) in everyday words before task IDs or file paths.
- **Truthful evidence:** Briefly name what you checked or could not check. Keep claims no stronger than the evidence, keep uncertainty explicit, and invent no facts, owners, or deadlines.
- **Spatial orientation (conditional):** Only on 3+ step arcs or 2+ parallel tracks, include a 1–3 line progress strip (`[✓] ... → [▶] ... → [ ] ...`) or 3-lane board (**Agent now / Needs you / In flight**). Skip it on simple 1-step answers.
- **Self-contained confirmation cues:**
  - Short human message/ping needed? Put a ready-to-paste 2–3 line draft directly under that item.
  - Warm in-thread agent move ready? Close with one plain sentence stating exact scope, worker mode (`sequential`, `parallel read-only`, or `parallel writers in isolated worktrees`), and stop gate so `"go"` works on the next turn without reloading this skill — never add a separate contract heading or bulleted spec on warm checkpoints.
  - Allow bare `"go"` **only** when a single unambiguous agent-executable move exists with no competing numbered human move. When multiple actionable moves coexist, give distinct short handles (`"close"`, `"spawn"`, `"both"`, or `"go on 2"`), and state plainly whether a close-out is a local file edit or a remote tracker write.
  - A packaged `explicit_only` skill owns the next step (check its posture in the catalog or skill metadata)? Give the user the host's direct invocation (for example `/v1-<skill>` or `$v1-<skill>`) — **never** offer `"go"` to run it or paraphrase away its checks.
  - Number items (`1, 2`) only when presenting multiple parallel moves or decisions, and reference only numbers you actually wrote.
  - After a confirmed `"go"` batch reaches its declared stop gate cleanly, report the concise outcome, verification evidence, and the reached gate so the user can act immediately.

Use the warm checkpoint shape below when helpful. Drop empty sections—never include a section just to dismiss an unrelated item, never repeat `**Next:**` inside `**Needs you:**`, and skip automatic offers to help. Give one pick by default; if the user asks for options, rank up to the requested number supported by evidence with your pick marked.

```markdown
**Next:** [one concrete action or batch, who takes it, and the recommendation — one sentence]

**Why:** [the deciding leverage: what it unblocks, what clock/risk it addresses, and what was checked or remains unknown]

**Also on the table:** [omit unless there is a genuine close call OR an unblocked parallel agent move]

**Needs you:** [omit if already covered in Next or if nothing requires human input/access]
```

## Examples

**Collapsing multiple questions:** The last turn ended with four questions on naming, file layout, test scope, and rollout. Answer: *"Next: confirm the file layout (recommended: split by domain — keeps tests isolated at the cost of two extra imports). I default to option A for naming and skip rollout for now; neither blocks implementation. Say `'go'` to implement sequentially with those defaults and run local tests, stopping before commit."*

**Unverified work before an external send:** A client email draft is due today, but the underlying numbers have not been reviewed yet. Answer: *"Next: verify the draft calculations before you send the email. Why: the email is due today, but the latest revision is unverified — sending now risks client-facing errors. Say `'go'` and I will check both sheets read-only and report any discrepancies before you send."*

**Warm batched `"go"` with isolated-worktree writers and stop gate:** An active branch needs two independent module updates, a local test run, and then a PR via `/v1-land-pr`. Answer: *"Next: finish both independent module edits and run the local test suite in one pass, stopping before `/v1-land-pr`. Why: both modules are independent and no decisions remain before PR readiness; git status confirms a clean index on `feat/cache-ttl`. Say `'go'` and I will run the two writers in isolated worktrees (or sequentially if worktree isolation is unavailable), integrate both in the parent, run the local test suite, and stop with the verified diff ready for you to invoke `/v1-land-pr`."*

For cold-handoff briefs, fresh-session launching, and a cold-handoff example, read [references/cold-handoff.md](references/cold-handoff.md).
