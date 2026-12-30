---
name: v1-prove-work
description: Record real browser behavior as a demo GIF or UI evidence. Use for "prove work", "record demo", or "visual proof" of a completed change.
allowed-tools:
  - Bash
  - Read
  - Write
  - Grep
  - Glob
---
# Prove Work

Record a browser interaction as a GIF for review. Save it locally or attach it to a verified GitHub PR when authorized.

## Recording or explanation

This skill records actual browser behavior. For a requested conceptual animation, use `v1-explainer-video`; an illustration is not proof that the implementation works. If a backend change cannot be recorded here, explain that limit rather than automatically substituting an animation. When the user requests a narrated explanation using an existing recording, pass that footage, what it demonstrates, and its verification limits to the video skill. Keep observed footage distinct from illustrative scenes.

## Quick Start

Typical invocations:
- Claude Code: `/v1-prove-work http://localhost:3000/settings --pr 42`
- Codex: invoke `v1-prove-work` from the skills menu or use `$v1-prove-work http://localhost:3000/settings --pr 42`

After recording confirmation, this captures the settings interaction and saves a GIF. With publication approval, attach it under `## Demo` on PR #42.

Without arguments, the skill infers the URL from the git diff and auto-detects the PR:

```text
/v1-prove-work
```

In Codex, the slash examples below map directly to `$v1-prove-work ...`.

## Usage

Typical invocations:
- Claude Code: `/v1-prove-work [url] [--pr NUMBER] [--no-upload]`
- Codex: invoke `v1-prove-work` from the skills menu or use `$v1-prove-work [url] [--pr NUMBER] [--no-upload]`

- `url` -- Override the target URL (default: inferred from context)
- `--pr NUMBER` -- PR number to embed the GIF into (default: auto-detected)
- `--no-upload` -- Save GIF locally without uploading to GitHub

## Workflow

### Step 1: Analyze Context

Determine what to demonstrate. Read the recent git diff to identify changed files:

```bash
git diff --name-only HEAD~1..HEAD 2>/dev/null || git diff --name-only --cached
```

**Decision tree:**

1. **User provided a URL** -> Use that URL directly
2. **Changed files include frontend code** (`.tsx`, `.jsx`, `.vue`, `.html`, `.css`, templates) -> Infer the route/page affected, construct localhost URL
3. **Changed files are backend only** (`.py`, `.rb`, `.go`, API routes with no views) -> Tell the user: "This change has no visual component. Skipping proof-of-work." and exit
4. **Changed files are config/infra, documentation, or otherwise have no visible output** -> Same as above, exit with message
5. **Cannot determine URL** -> Ask the user for the URL

When inferring the URL, look for:
- Route definitions in the changed files
- Component/page names that map to routes
- Test files that reference specific URLs

Default base URL: `http://localhost:3000` (override if project uses a different port).

Verify the URL is reachable before recording:

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/ROUTE
```

If the server is not running (connection refused), find its foreground start
command and port in the project's scripts or docs. Include starting it in the
Step 2 confirmation, then use the server helper in Step 4. If you cannot find
the command, ask the user to start the server.

### Step 2: Confirm Capture and Check Prerequisites

Before launching any browser, including a headless prerequisite check, or
taking any capture, get the user's explicit confirmation of the target URL,
interaction, intended output, and any server command you will start. Skill
selection, a request for a PR description, or an inferred route cannot
authorize a browser launch.
If confirmation is pending, stop after proposing the recording scope.

Do this only after Step 1 establishes a visual target that is reachable or has
a known start command. Backend-only and configuration-only changes exit before
any environment or package setup.
Reuse a suitable project-local Python virtual environment if one exists;
otherwise create the default below. Use its Python for dependency checks,
package installation, Playwright browser setup, recording, and GIF conversion.
Environment setup is part of the requested recording workflow; follow the
user's existing scope and local policy without a redundant approval loop.

```bash
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
# Set this to the existing project-local environment when reusing one.
VENV_DIR="$REPO_ROOT/.venv/prove-work"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  python3 -m venv "$VENV_DIR" || exit 1
fi
PYTHON="$VENV_DIR/bin/python"
if ! "$PYTHON" -c "import playwright; import av; from PIL import Image" 2>/dev/null; then
  "$PYTHON" -m pip install playwright av pillow || exit 1
fi
if ! "$PYTHON" -c "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); p.chromium.launch(headless=True).close(); p.stop()" 2>/dev/null; then
  "$PYTHON" -m playwright install chromium || exit 1
fi

# gifsicle is optional; conversion works without it.
command -v gifsicle >/dev/null 2>&1 || echo "WARNING: gifsicle not found; optional optimization will be skipped."
printf '%s\n' "$PYTHON"
```

Record the emitted absolute Python path. Replace `<selected-python>` below
with that exact path in every fresh shell. If setup fails, report the failure
before recording. The converter reports missing dependencies and exits; it
does not install packages or change the active Python environment.

### Step 3: Generate Interaction Script

Create one directory for this run and keep its exact path through the following
steps. Write a Python Playwright script to `$RUN_DIR/interact.py` that
demonstrates the feature. Do not reuse or clear another run's directory.

```bash
RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/v1-proof-run.XXXXXX")"
printf '%s\n' "$RUN_DIR"
```

Record the emitted absolute path. Shell variables do not persist across tool
calls. Replace `<recorded-run-directory>` below with that exact path in each
fresh shell; never create another directory for a later step.

Read [references/recording-patterns.md](references/recording-patterns.md) for the script template, interaction patterns, and timing guidelines. Use the template from that file as the starting point -- fill in the interaction section based on context analysis.

### Step 4: Execute Recording

```bash
RUN_DIR="<recorded-run-directory>"
PYTHON="<selected-python>"
# Run the interaction script
"$PYTHON" "$RUN_DIR/interact.py" "$RUN_DIR"
```

If the user confirmed starting the server, run the same script through
[with_server.py](scripts/with_server.py) instead. Resolve `PLUGIN_ROOT` as
described in Step 5.

```bash
RUN_DIR="<recorded-run-directory>"
PYTHON="<selected-python>"
SKILL_DIR="$("${PLUGIN_ROOT:?}/scripts/resolve-skill-root.sh" v1-prove-work scripts/with_server.py)" || exit 1

"$PYTHON" "$SKILL_DIR/scripts/with_server.py" \
  --server "<confirmed-start-command>" --port <port> \
  -- "$PYTHON" "$RUN_DIR/interact.py" "$RUN_DIR"
```

Use a foreground server on macOS or Linux. Repeat `--server` and `--port` for
each extra server. The helper refuses occupied ports. Keep the script's page
assertions because a TCP connection only proves a listener is present.

The helper stops the process groups it starts. Avoid supervisors that detach
children into other groups. If a port still accepts connections after cleanup,
the helper reports it and exits unsuccessfully. Check the supervisor before
retrying. Never kill a process solely because it owns that port. On startup
failure the helper shows up to 4 KiB of recent server output. Keep logs local
and redact sensitive values before sharing.

If the script fails, read the error output. Common issues:
- **Selector not found** -> Take a screenshot first to inspect the page, then adjust selectors
- **Timeout** -> Increase `wait_for_load_state` timeout or check if the server is responding
- **Navigation error** -> Verify the URL is correct

### Step 5: Convert to GIF

Use the [resolver](../../scripts/resolve-skill-root.sh) from the package that
loaded this skill. Set `PLUGIN_ROOT` to its verified absolute root (two levels
above the skill directory). Stop if that package or helper is unavailable.

```bash
RUN_DIR="<recorded-run-directory>"
PYTHON="<selected-python>"
SKILL_DIR="$("${PLUGIN_ROOT:?}/scripts/resolve-skill-root.sh" v1-prove-work scripts/video_to_gif.py)" || exit 1

"$PYTHON" "$SKILL_DIR/scripts/video_to_gif.py" \
  --input "$RUN_DIR" \
  --output "$RUN_DIR/demo.gif" \
  --max-size-mb 10
```

The script:
1. Finds the most recent .webm in the input directory
2. Decodes frames via pyav at 10fps
3. Quantizes and assembles into GIF via Pillow
4. Optimizes with gifsicle (if available)
5. Progressively reduces quality if over 10MB

Every size-reduction attempt preserves the complete recording. If it cannot
fit, report the failure and make a shorter recording of the complete action
and its result. Inspect the GIF's important states and final feedback before
calling it proof; successful encoding alone does not establish the behavior.

### Step 6: Upload and Embed

**For local-only proof or when publication is unconfirmed:** Report the local path and stop.

**Auto-detect PR number** (if not provided):

```bash
gh pr view --json number --jq .number 2>/dev/null
```

**If upload and PR editing are authorized**, verify the PR URL, base repository, and number before uploading and embedding:

```bash
RUN_DIR="<recorded-run-directory>"
PYTHON="<selected-python>"
# Reuse the $SKILL_DIR resolved in Step 5 (re-run that resolver block first if this is a fresh shell).
"$PYTHON" "$SKILL_DIR/scripts/video_to_gif.py" \
  --input "$RUN_DIR" \
  --output "$RUN_DIR/demo.gif" \
  --max-size-mb 10 \
  --upload \
  --repo <verified-host/owner/repo> \
  --pr <verified-number>
```

**If no PR exists**, save locally and report:

```
GIF saved to: <actual-run-directory>/demo.gif
No open PR found for this branch. Run the `v1-prove-work` skill again with `--pr NUMBER` after creating a PR, or use `--no-upload` to keep the GIF local.
```

### Step 7: Report Result

After completion, report:

```
Proof of work recorded!

  GIF: <actual-run-directory>/demo.gif (X.X MB)
  URL: https://github.com/owner/repo/releases/download/media-assets/demo-pr42-20260224-143022.gif
  PR:  #42 -- ## Demo section updated

Recorded: [brief description of what was demonstrated]
```

## Examples

**Example 1: New settings page**

```
Input:  /v1-prove-work
Diff:   app/pages/settings.tsx, app/api/settings.ts
Output:
  Proof of work recorded!
    GIF: <actual-run-directory>/demo.gif (1.8 MB)
    URL: https://github.com/acme/app/releases/download/media-assets/demo-pr12-20260224-091500.gif
    PR:  #12 -- ## Demo section updated
    Recorded: Navigated to /settings, filled display name, clicked Save, showed success toast
```

**Example 2: Explicit URL with PR number**

```
Input:  /v1-prove-work http://localhost:5173/dashboard --pr 27
Output:
  Proof of work recorded!
    GIF: <actual-run-directory>/demo.gif (2.4 MB)
    URL: https://github.com/acme/app/releases/download/media-assets/demo-pr27-20260224-143000.gif
    PR:  #27 -- ## Demo section updated
    Recorded: Navigated to /dashboard, scrolled through widgets, toggled dark mode
```

**Example 3: Backend-only change**

```
Input:  /v1-prove-work
Diff:   app/services/billing.py, tests/test_billing.py
Output: This change has no visual component. Skipping proof-of-work.
```

**Example 4: Local only**

```
Input:  /v1-prove-work --no-upload
Output:
  GIF saved to: <actual-run-directory>/demo.gif (1.1 MB)
```

## Error Handling

| Error | Action |
|---|---|
| Dev server not running | Offer to start it through `with_server.py`, or ask the user to start it |
| Playwright not installed | Auto-install via pip + playwright install chromium |
| No .webm produced | Check interact.py output, report the error |
| GIF exceeds 10MB after all reductions | Report the size, suggest a shorter recording |
| gh CLI not authenticated | Report the error, suggest `gh auth login` |
| No visual changes detected | Tell the user, exit cleanly |

## Reference Files

- **[references/recording-patterns.md](references/recording-patterns.md)** -- What to record for each change type, interaction patterns, timing, script template
