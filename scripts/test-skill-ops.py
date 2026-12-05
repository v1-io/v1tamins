#!/usr/bin/env python3
"""Offline unit tests for plugins/v1tamins/skills/v1-skilling-it/scripts/skill_ops.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it/scripts/skill_ops.py"
LINT_SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it/scripts/lint_skill.py"
SKILLING_IT_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it"
BIGXTHA_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-bigxtha-plugin"


def run_ops(*args: str, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )


def run_lint(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(LINT_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestSkillOpsSchema(unittest.TestCase):
    def test_describe_schema_exposes_write_contract(self) -> None:
        proc = run_ops("--describe-schema")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        schema = json.loads(proc.stdout)
        self.assertEqual(schema["tool"], "skill_ops")
        self.assertEqual(schema["operations"], ["inspect", "init", "upsert-metadata"])
        self.assertEqual(
            schema["request_input_modes"]["accepted"],
            ["file_path", "stdin_dash", "inline_json"],
        )
        invariants = schema["write_mode_invariants"]
        self.assertEqual(invariants["optimistic_concurrency"]["field"], "expected_digests")
        self.assertTrue(invariants["atomic_writes"])
        self.assertTrue(invariants["preserve_skill_body_on_upsert"])
        self.assertIn("explicit_only", invariants["posture_parity"])
        self.assertIn("changed_paths", schema["receipt_fields"])
        self.assertIn("digests", schema["receipt_fields"])
        self.assertIn("lint_schema", schema)


class TestSkillOpsInitAndUpsert(unittest.TestCase):
    def test_init_inline_json_dry_run_and_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "sample-writer"
            payload = {
                "description": "Scaffolds sample configs cleanly. Use when creating a sample config.",
                "body": "# Sample Writer\n\nFollow the deterministic contract.\n",
                "invocation_posture": "selective_implicit",
                "side_effects": ["external_write"],
                "openai": {
                    "interface": {
                        "display_name": "Sample Writer",
                        "short_description": "Scaffold sample configs cleanly",
                        "default_prompt": "Use $sample-writer to scaffold a sample config.",
                    }
                },
            }
            inline = json.dumps(payload)

            # Dry run leaves disk untouched
            dry = run_ops("init", str(target), "--request", inline, "--host", "all", "--root", str(root), "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            dry_res = json.loads(dry.stdout)
            self.assertTrue(dry_res["ok"])
            self.assertTrue(dry_res["dry_run"])
            self.assertEqual(dry_res["changed_paths"], ["SKILL.md", "agents/openai.yaml"])
            self.assertFalse(target.exists())

            # Real write succeeds and passes lint_skill.py
            real = run_ops("init", str(target), "--request", inline, "--host", "all", "--root", str(root))
            self.assertEqual(real.returncode, 0, real.stderr)
            res = json.loads(real.stdout)
            self.assertTrue(res["ok"])
            self.assertFalse(res["dry_run"])
            self.assertEqual(res["changed_paths"], ["SKILL.md", "agents/openai.yaml"])
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertTrue((target / "agents/openai.yaml").is_file())

            lint_proc = run_lint(str(target), "--host", "all", "--json")
            self.assertEqual(lint_proc.returncode, 0, lint_proc.stdout)

            # Second init refuses to overwrite
            again = run_ops("init", str(target), "--request", inline, "--host", "all", "--root", str(root))
            self.assertEqual(again.returncode, 1)
            err = json.loads(again.stderr)
            self.assertEqual(err["error"]["code"], "target_already_exists")

    def test_init_stdin_explicit_only_syncs_paired_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "release-helper"
            payload = {
                "description": "Runs release verification steps. Use when explicitly asked to release.",
                "invocation_posture": "explicit_only",
                "side_effects": ["git_remote"],
                "openai": {
                    "interface": {
                        "display_name": "Release Helper",
                        "short_description": "Run release verification steps",
                        "default_prompt": "Use $release-helper to verify a release.",
                    }
                },
            }
            proc = run_ops(
                "init",
                str(target),
                "--request",
                "-",
                "--host",
                "all",
                "--root",
                str(root),
                stdin_text=json.dumps(payload),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            skill_text = (target / "SKILL.md").read_text(encoding="utf-8")
            openai_text = (target / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn("disable-model-invocation: true", skill_text)
            self.assertIn("allow_implicit_invocation: false", openai_text)
            self.assertIn("invocation_posture: explicit_only", openai_text)

            lint_proc = run_lint(str(target), "--host", "all", "--json")
            self.assertEqual(lint_proc.returncode, 0, lint_proc.stdout)

    def test_upsert_metadata_preserves_body_enforces_concurrency_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "paired-skill"
            init_payload = {
                "description": "Initial description for paired skill. Use when testing metadata sync.",
                "body": "# Paired Skill\n\nKeep this exact body\nwith multiple lines and `inline code`.\n",
                "invocation_posture": "implicit",
                "openai": {
                    "interface": {
                        "display_name": "Paired Skill",
                        "short_description": "Test metadata sync",
                        "default_prompt": "Use $paired-skill to test metadata sync.",
                    }
                },
            }
            p_init = run_ops("init", str(target), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root))
            self.assertEqual(p_init.returncode, 0, p_init.stderr)

            # Inspect captures digests
            p_insp = run_ops("inspect", str(target), "--host", "all", "--root", str(root))
            self.assertEqual(p_insp.returncode, 0, p_insp.stderr)
            insp = json.loads(p_insp.stdout)
            digests = insp["digests"]

            # Stale expected_digests fails closed with conflict_digest_mismatch
            stale_req = {
                "invocation_posture": "explicit_only",
                "expected_digests": {"SKILL.md": "0" * 64},
            }
            p_stale = run_ops("upsert-metadata", str(target), "--request", json.dumps(stale_req), "--host", "all", "--root", str(root))
            self.assertEqual(p_stale.returncode, 1)
            self.assertEqual(json.loads(p_stale.stderr)["error"]["code"], "conflict_digest_mismatch")

            # Valid file-path request upgrades posture across BOTH paired files and preserves body verbatim
            req_file = root / "update.json"
            req_file.write_text(
                json.dumps({
                    "invocation_posture": "explicit_only",
                    "side_effects": ["external_write"],
                    "expected_digests": digests,
                }),
                encoding="utf-8",
            )
            p_up = run_ops("upsert-metadata", str(target), "--request", str(req_file), "--host", "all", "--root", str(root))
            self.assertEqual(p_up.returncode, 0, p_up.stderr)
            up = json.loads(p_up.stdout)
            self.assertEqual(up["changed_paths"], ["SKILL.md", "agents/openai.yaml"])

            skill_after = (target / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("disable-model-invocation: true", skill_after)
            self.assertTrue(
                skill_after.endswith("# Paired Skill\n\nKeep this exact body\nwith multiple lines and `inline code`.\n")
            )
            openai_after = (target / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn("allow_implicit_invocation: false", openai_after)
            self.assertIn("invocation_posture: explicit_only", openai_after)
            self.assertIn("- external_write", openai_after)

            # Idempotent re-run reports changed_paths == []
            p_idem = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"invocation_posture": "explicit_only", "expected_digests": up["digests"]}),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(p_idem.returncode, 0, p_idem.stderr)
            self.assertEqual(json.loads(p_idem.stdout)["changed_paths"], [])

            # Downgrading back to selective_implicit removes disable-model-invocation
            p_down = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"invocation_posture": "selective_implicit"}),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(p_down.returncode, 0, p_down.stderr)
            self.assertNotIn("disable-model-invocation", (target / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn("allow_implicit_invocation: true", (target / "agents/openai.yaml").read_text(encoding="utf-8"))

    def test_posture_conflict_and_validation_failure_preserve_original(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "guard-skill"
            init_payload = {
                "description": "Guards sample writes. Use when testing atomic rollback.",
                "invocation_posture": "implicit",
                "openai": {
                    "interface": {
                        "display_name": "Guard Skill",
                        "short_description": "Guard sample writes",
                        "default_prompt": "Use $guard-skill to guard sample writes.",
                    }
                },
            }
            self.assertEqual(
                run_ops("init", str(target), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root)).returncode,
                0,
            )
            before_skill = (target / "SKILL.md").read_text(encoding="utf-8")
            before_openai = (target / "agents/openai.yaml").read_text(encoding="utf-8")

            # Implicit posture + non-empty side_effects must fail closed
            bad_posture = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"invocation_posture": "implicit", "side_effects": ["git_remote"]}),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(bad_posture.returncode, 1)
            self.assertEqual(json.loads(bad_posture.stderr)["error"]["code"], "posture_parity_conflict")

            # Invalid frontmatter name mismatch must fail closed before writing
            bad_name = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"frontmatter": {"name": "wrong-name"}}),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(bad_name.returncode, 1)
            self.assertEqual(json.loads(bad_name.stderr)["error"]["code"], "validation_failed")

            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), before_skill)
            self.assertEqual((target / "agents/openai.yaml").read_text(encoding="utf-8"), before_openai)

    def test_path_containment_rejects_traversal_and_escaping_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            allowed = base / "allowed"
            outside = base / "outside"
            allowed.mkdir()
            outside.mkdir()

            # Traversal rejected
            p_trav = run_ops(
                "init",
                str(allowed / "../outside/evil-skill"),
                "--request",
                json.dumps({"description": "Should be rejected."}),
                "--host",
                "portable",
                "--root",
                str(allowed),
            )
            self.assertEqual(p_trav.returncode, 2)
            self.assertEqual(json.loads(p_trav.stderr)["error"]["code"], "path_escapes_root")

            # Escaping symlink rejected
            outside_skill = outside / "escaped-skill"
            outside_skill.mkdir()
            (outside_skill / "SKILL.md").write_text("---\nname: escaped-skill\ndescription: Outside.\n---\n", encoding="utf-8")
            link_path = allowed / "escaped-skill"
            link_path.symlink_to(outside_skill)

            p_sym = run_ops("inspect", str(link_path), "--host", "portable", "--root", str(allowed))
            self.assertEqual(p_sym.returncode, 2)
            self.assertEqual(json.loads(p_sym.stderr)["error"]["code"], "path_escapes_root")

    def test_live_v1tamins_skills_inspect_cleanly(self) -> None:
        for skill_dir in (SKILLING_IT_DIR, BIGXTHA_DIR):
            proc = run_ops("inspect", str(skill_dir), "--host", "all")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["ok"])
            self.assertTrue(data["lint"]["ok"])
            self.assertEqual(data["lint"]["errors"], 0)


if __name__ == "__main__":
    unittest.main()
