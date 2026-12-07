# Cold Handoff Brief and Fresh-Session Launch

Load this reference **only** when preparing a cold handoff — a zero-history receiver (finished goal moving to a new area, mid-goal context reset, overnight/unattended or parallel cold-agent run, or an explicit brief request). Keep routine warm checkpoints in `SKILL.md` without loading this file.

## 1. Structured brief shape

Keep the brief dense (~120–250 words), using durable shared-workspace pointers instead of pasted code, zero secrets, and zero conversational back-references (`"as we discussed"`). When closing out the current thread, add at most a 1–2 line warm wrapper above the brief. Emit at most **one** cold-handoff brief (for `#1`) when presenting ranked project priorities.

```markdown
Goal: [what to accomplish and why it matters]
Context: [repo-relative paths, branch/commit/PR/issue IDs, plan paths, dirty-tree notes, and thread-only settled decisions not yet on disk]
Done looks like: [exact deliverable, format, and stop boundary]
Avoid: [OPTIONAL — include ONLY when grounded in verified dead ends, rejected approaches, or real constraints; omit rather than pad]
Check your work: [concrete verification step or critical review before reporting back]

[OPTIONAL — include "Before you start, ask up to 3–5 questions about anything unclear." ONLY when real unknowns remain; NEVER include in overnight, unattended, or headless briefs]
```

## 2. Readiness gate (same rule for launch and paste)

Apply the same readiness bar whether the brief will be launched directly or pasted manually:

- **Overnight, unattended, or headless runs:** Never emit a clarifying-questions line (an unattended agent would stall waiting for a human).
  - **Safe default exists:** Put the chosen default and an explicit hard-stop rule (never push, merge, send, or delete unattended) directly inside the runnable brief.
  - **Blocking unknown with no safe default:** Ask the user in the checkpoint now and **hold the runnable brief until answered** — never label a placeholder brief (`<OptionA|OptionB>`) as ready to paste or launch.
- **`explicit_only` skill boundaries:** Check the posture of any skill that owns the next step. Never translate an `explicit_only` workflow (such as PR landing or full unit orchestration) into plain-language instructions that perform its side effects while stripping its safety checks. A bare `"spawn"` may launch a fresh session only for authorized preparation; when direct invocation is required, give the user the host's actual invocation (or preserve explicit user authorization already given for that exact scope and skill).

## 3. Capability preflight before offering direct launch

Offer `"go"` (or `"spawn"` / `"both"` when a close-out coexists) to launch a fresh session **only** when **both** hold:

1. The active runtime exposes an **independent, user-accessible top-level session/thread creator** (one that returns a session handle/link the user can open and that outlives this thread). Child subagent or worker-delegation tools do **not** qualify.
2. The chosen launch operation can actually honor **every** parameter the offer states: target project, model (or documented model inheritance — never guess a model slug or claim inheritance unless the host operation documents it), workspace mode and base branch, and initial prompt.

When either condition fails, omit any launch offer and present the brief as ready-to-paste.

## 4. Visible launch offer (self-contained for Turn 2)

Because Turn 2 may not reload this skill, include the exact launch contract right under the brief:

- **Target checkout inspection:** Inspect the target checkout's live git status first (if shell/git inspection is unavailable, say so explicitly).
- **Visible parameters:** State **Project** (default: current project), **Model** (current model or documented `"current (inherited)"`), and **Workspace mode**:
  - Default `worktree` (naming the base branch: default branch for unrelated work or overnight runs; `HEAD` only when continuing the active branch) for unrelated areas, overnight runs, or dirty target checkouts.
  - Allow `shared` only when the target checkout is clean with no concurrent writer, read-only, or intentionally continuing uncommitted in-place work.
  - If the brief depends on uncommitted local files that a fresh `worktree` from `HEAD` would omit, do not merely warn — either commit/save them first, bind the original worktree intentionally when appropriate, or stop with the missing input named.
- **Unambiguous handles:** Allow bare `"go"` only when launching is the sole move. When a last-mile close-out coexists, give distinct handles (`"close"`, `"spawn"`, `"both"`) and distinguish plainly whether `"close"` is a local file edit or a remote tracker write. Note that inline overrides (`"go, use worktree"`, `"spawn in <other-repo>"`) are accepted.

## 5. Pre-launch check and launch outcomes (on confirmation)

Include these rules in the confirmation behavior so Turn 2 executes safely:

- **Always re-verify right before launch:** Immediately before launching — on **every** confirmation (`"go"`, `"spawn"`, `"both"` after close-out finishes, or an inline override) — re-check the actual target checkout, base branch, concurrent writers, and required inputs. If the user overrode the target repo (`"spawn in <other-repo>"`), confirm the launch operation supports that target and that the brief's issue/paths still identify the intended work there. Pause to confirm if the live state drifted, a required input exists only in an uncommitted checkout, or the override creates a mismatch.
- **Sequencing `"both"`:** Finish and verify the close-out before launching. If close-out succeeds and launch later fails or is uncertain, report the completed close-out separately so recovery resumes at launch without redoing it.
- **Confirmed success:** Return the session handle/link, target project, model, workspace path or branch, and whether the current thread is done.
- **Unknown / timed-out launch outcome (lost reply):** Do **not** blindly re-launch or immediately tell the user to paste (which can create duplicate workers). First check host session readback or retry with the same idempotent request ID where supported; if still unverified, report the uncertain state explicitly before offering manual paste.
- **Confirmed failure:** Report the exact error and preserve the ready-to-paste brief; never silently downgrade `worktree` to `shared` and never execute the cold task inside the current thread.

## Example

**Finished goal with remote ticket close-out + spawnable cold handoff:** Live checks confirm the fix is merged and today's scheduled run passed (`exit 0`), remote ticket `#99` is still open, and issue `#412` is the top backlog priority.

- *Warm wrapper:* *"This goal is done — I checked the installed build and today's run passed. Last-mile: working tree is clean; remote ticket `#99` is still open. Next priority (open issues): `#412` webhook retry timeouts."*
- *Structured brief:*

```markdown
Goal: Fix webhook retry timeouts (#412) so failed partner deliveries stop backing up the worker queue.
Context: Start in worker/hooks.py and tests/test_hooks.py; inspect the last 3 failure logs under logs/hooks/. Keep the existing exponential backoff contract.
Done looks like: Root cause verified, smallest fix implemented with regression tests, and local suite green; stop before pushing or opening a PR.
Avoid: Increasing global HTTP timeouts (rejected in #389 because it starves worker threads).
Check your work: Run the hooks unit suite and verify the retry-timeout case reproduces before the fix and passes after.
```

- *Confirmation line (when top-level launch supports all parameters):* *"Launch target: current repo, model current (inherited), `worktree` from `main` (target checkout clean; re-checked before launch). Reply `'close'` to close remote ticket `#99`, `'spawn'` to launch `#412`, or `'both'` to close `#99` first then launch."* *(When the host lacks a qualifying top-level session creator or cannot honor every stated parameter, omit the launch line, present the brief as ready-to-paste, and offer `'close'` for remote ticket `#99` only.)*
