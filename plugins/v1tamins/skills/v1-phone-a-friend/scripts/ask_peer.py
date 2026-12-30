#!/usr/bin/env python3
"""Ask one other agent CLI a read-only question and save its answer.

Runs in the foreground until the peer answers, fails, or times out. Prints one
JSON result and exits 0 only when the peer finished with an answer and the
repository did not change. Changes to ignored files are not detected.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

# Peers use the subscription login. A stray API key would silently bill instead.
API_KEYS = {
    "claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_API_KEY"),
    "codex": ("OPENAI_API_KEY", "OPENAI_AUTH_TOKEN", "CODEX_API_KEY"),
    "cursor-agent": ("CURSOR_API_KEY", "CURSOR_API_KEY_FILE", "GROK_BUILD_API_KEY"),
    "agy": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_API_KEY"),
}
# These switch Claude to a separately billed cloud account.
CLAUDE_CLOUD = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
CODEX_TOOL_FEATURES = ("apps", "plugins", "hooks", "browser_use", "in_app_browser", "computer_use")


def build_command(cli, repo, run_dir, material, prompt, model=None, effort=None):
    """Return (argv, stdin text). Every recipe is read-only.

    `material` holds the prompt and any saved diff, which may sit outside the repository.
    """
    options = ["--model", model] if model else []
    if effort:
        if cli == "cursor-agent":
            raise ValueError("cursor-agent has no effort option; choose a model ID that includes the level")
        options += ["--effort", effort]
    if cli == "codex":
        # The sandbox limits shell commands only. Connectors, plugins and browser
        # control act outside it, so turn off every source of those tools.
        disabled = [flag for name in CODEX_TOOL_FEATURES for flag in ("--disable", name)]
        return ["codex", "exec", "--sandbox", "read-only", "--ignore-user-config", *disabled, "--ephemeral",
                "--skip-git-repo-check", "--cd", str(repo), "--output-last-message",
                str(run_dir / "answer.md"), *options, "-"], prompt
    if cli == "claude":
        return ["claude", "-p", "--tools", "Read,Grep,Glob", "--allowedTools", "Read,Grep,Glob",
                "--disallowedTools", "mcp__*", "--strict-mcp-config", "--no-chrome", "--permission-mode", "dontAsk",
                "--setting-sources", "", "--no-session-persistence", "--add-dir", str(material), *options], prompt
    if cli == "cursor-agent":
        return ["cursor-agent", "-p", "--mode", "ask", "--trust", "--workspace", str(repo),
                "--add-dir", str(material), *options, prompt], None
    return ["agy", "--mode", "plan", "--sandbox", "--no-server", "--add-dir", str(repo), "--add-dir", str(material),
            *options, "--print", prompt], None


def peer_environment(cli, use_api_key):
    keep = API_KEYS[cli] if use_api_key else ()
    drop = {name for names in API_KEYS.values() for name in names if name not in keep}
    if not use_api_key:
        drop.update(CLAUDE_CLOUD)
    return {name: value for name, value in os.environ.items() if name not in drop}


def stored_api_key(cli, env):
    """True when the CLI's saved login is itself an API key."""
    probe = {"codex": ["codex", "login", "status"], "claude": ["claude", "auth", "status"]}.get(cli)
    if not probe:
        return False
    result = subprocess.run(probe, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    return bool(re.search(r'api[ _-]?key', re.sub(r'"apiKeySource": *(null|"none")', "",
                                                    result.stdout + result.stderr), re.I))


def fingerprint(repo):
    """Digest of HEAD, tracked edits and untracked files; None outside Git."""
    digest = hashlib.sha256()
    for args in (["status", "--porcelain=v1", "--branch"], ["diff", "HEAD", "--binary"]):
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
        if result.returncode and args[0] == "status":
            return None
        digest.update(result.stdout)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True)
    digest.update(head.stdout)
    untracked = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--others", "--exclude-standard"],
                               capture_output=True).stdout
    for name in filter(None, untracked.split(b"\0")):
        path = Path(os.fsdecode(os.path.join(os.fsencode(repo), name)))
        digest.update(name)
        # Size and times are enough to notice an edit without reading large files.
        info = path.lstat() if path.is_symlink() or path.exists() else None
        digest.update(repr(info and (info.st_size, info.st_mtime_ns, info.st_ctime_ns)).encode())
    return digest.hexdigest()


def run(command, stdin_text, env, repo, run_dir, timeout):
    """Run the peer in its own process group so a timeout stops its children too."""
    def stop(*_):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # Already gone; macOS reports PermissionError for an exiting group.

    with open(run_dir / "stdout.txt", "wb") as out, open(run_dir / "stderr.txt", "wb") as err:
        process = subprocess.Popen(command, cwd=repo, env=env, stdout=out, stderr=err, start_new_session=True,
                                   stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL)
        for number in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, lambda received, _: (stop(), sys.exit(128 + received)))
        try:
            process.communicate(stdin_text.encode() if stdin_text is not None else None, timeout=timeout)
            return process.returncode
        except subprocess.TimeoutExpired:
            return None
        finally:
            stop()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cli", required=True, choices=sorted(API_KEYS))
    parser.add_argument("--prompt-file", required=True, type=Path)
    parser.add_argument("--run-dir", required=True, type=Path, help="new or empty scratch directory for this peer")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="directory the peer may read (default: cwd)")
    parser.add_argument("--model", help="exact model ID or alias; omit for the CLI's default")
    parser.add_argument("--effort")
    parser.add_argument("--timeout", type=int, default=1500, help="seconds (default: 1500)")
    parser.add_argument("--use-api-key", action="store_true", help="allow billing through this CLI's API key")
    parser.add_argument("--dry-run", action="store_true", help="print the command without contacting the peer")
    args = parser.parse_args()

    repo, run_dir = args.repo.resolve(), args.run_dir.resolve()
    try:
        prompt = args.prompt_file.read_text(encoding="utf-8")
        if not prompt.strip():
            raise ValueError("the prompt file is empty")
        if not repo.is_dir():
            raise ValueError(f"no such directory: {repo}")
        command, stdin_text = build_command(args.cli, repo, run_dir, args.prompt_file.resolve().parent, prompt, args.model, args.effort)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.dry_run:
        print(json.dumps({"state": "dry_run", "command": command}))
        return 0
    if not shutil.which(args.cli):
        parser.error(f"{args.cli} is not installed")
    if run_dir.is_dir() and any(run_dir.iterdir()):
        parser.error(f"run directory is not empty: {run_dir}")
    env = peer_environment(args.cli, args.use_api_key)
    if not args.use_api_key and stored_api_key(args.cli, env):
        parser.error(f"{args.cli} is signed in with an API key; pass --use-api-key only if the user agreed to that cost")

    run_dir.mkdir(parents=True, exist_ok=True)
    before, started = fingerprint(repo), time.monotonic()
    code = run(command, stdin_text, env, repo, run_dir, args.timeout)
    answer = run_dir / "answer.md"
    if args.cli != "codex":
        answer.write_bytes((run_dir / "stdout.txt").read_bytes())
    has_answer = answer.is_file() and bool(answer.read_text(encoding="utf-8", errors="replace").strip())
    state = "timed_out" if code is None else "failed" if code else "complete" if has_answer else "empty"
    changed = None if before is None else fingerprint(repo) != before
    print(json.dumps({
        "state": state, "cli": args.cli, "model_requested": args.model or "CLI default", "exit_code": code,
        "seconds": round(time.monotonic() - started), "answer": str(answer) if has_answer else None,
        "log": str(run_dir / "stderr.txt"), "repo_changed": changed,
    }, indent=2))
    return 0 if state == "complete" and not changed else 1


if __name__ == "__main__":
    sys.exit(main())
