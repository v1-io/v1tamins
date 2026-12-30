#!/usr/bin/env python3
"""Offline checks for the peer helper, using stand-in CLIs on PATH."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

HELPER = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills/v1-phone-a-friend/scripts/ask_peer.py"


class AskPeerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "file.txt").write_text("one\n")
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "init"]):
            subprocess.run([*git, *args], check=True)
        (self.root / "bin").mkdir()
        (self.root / "prompt.txt").write_text("What is wrong?\n")

    def fake(self, name, body):
        path = self.root / "bin" / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def ask(self, cli, *args, env=None):
        result = subprocess.run(
            [sys.executable, str(HELPER), "--cli", cli, "--prompt-file", str(self.root / "prompt.txt"),
             "--run-dir", str(self.root / "run"), "--repo", str(self.repo), *args],
            env={"PATH": f"{self.root / 'bin'}:{os.environ['PATH']}", "HOME": str(self.root), **(env or {})},
            capture_output=True, text=True, timeout=30)
        return result, json.loads(result.stdout) if result.stdout else None

    def test_every_recipe_is_read_only(self):
        required = {
            "codex": ["--sandbox read-only", "--ignore-user-config", "--disable apps", "--disable plugins"],
            "claude": ["--tools Read,Grep,Glob", "--disallowedTools mcp__*", "--strict-mcp-config",
                       "--permission-mode dontAsk"],
            "cursor-agent": ["--mode ask"],
            "agy": ["--mode plan", "--sandbox"],
        }
        for cli, flags in required.items():
            with self.subTest(cli=cli):
                result, output = self.ask(cli, "--dry-run")
                self.assertEqual(result.returncode, 0, result.stderr)
                command = " ".join(output["command"])
                for flag in flags:
                    self.assertIn(flag, command)
                self.assertNotRegex(command, r"bypass|skip-permissions|--force|--yolo|--approve-mcps")
                self.assertFalse((self.root / "run").exists())

    def test_api_keys_are_removed_unless_allowed_for_that_cli(self):
        self.fake("agy", 'echo "gemini=${GEMINI_API_KEY:-none} openai=${OPENAI_API_KEY:-none}"')
        keys = {"GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o"}
        _, output = self.ask("agy", env=keys)
        self.assertEqual(Path(output["answer"]).read_text(), "gemini=none openai=none\n")
        (self.root / "run").rename(self.root / "first")
        _, output = self.ask("agy", "--use-api-key", env=keys)
        self.assertEqual(Path(output["answer"]).read_text(), "gemini=g openai=none\n")

    def test_api_key_login_is_refused_before_contacting_the_peer(self):
        self.fake("codex", '[ "$1" = login ] && { echo "Logged in using an API key"; exit 0; }; touch "$HOME/contacted"')
        result, _ = self.ask("codex")
        self.assertEqual(result.returncode, 2)
        self.assertIn("API key", result.stderr)
        self.assertFalse((self.root / "contacted").exists())

    def test_prompt_reaches_codex_and_its_final_message_is_the_answer(self):
        self.fake("codex", '[ "$1" = login ] && { echo "Logged in using ChatGPT"; exit 0; }\n'
                           'while [ "$1" != --output-last-message ]; do shift; done; cat > "$2"; echo progress')
        result, output = self.ask("codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(output["answer"]).read_text(), "What is wrong?\n")

    def test_failures_and_repository_changes_are_not_success(self):
        for body, expected in (("exit 3", ("failed", False)), ("true", ("empty", False)),
                               ("echo ok; echo two >> file.txt", ("complete", True))):
            with self.subTest(body=body):
                self.fake("agy", body)
                result, output = self.ask("agy")
                self.assertEqual(result.returncode, 1)
                self.assertEqual((output["state"], output["repo_changed"]), expected)
                (self.root / "run").rename(self.root / f"done-{expected[0]}")

    def test_timeout_stops_the_peer_and_its_children(self):
        self.fake("agy", '(sleep 3; touch "$HOME/survived") & sleep 20')
        started = time.monotonic()
        result, output = self.ask("agy", "--timeout", "1")
        self.assertEqual((result.returncode, output["state"]), (1, "timed_out"))
        time.sleep(max(0, 4 - (time.monotonic() - started)))
        self.assertFalse((self.root / "survived").exists())


if __name__ == "__main__":
    unittest.main()
