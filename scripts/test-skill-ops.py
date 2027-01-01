#!/usr/bin/env python3
"""Offline unit tests for plugins/v1tamins/skills/v1-skilling-it/scripts/skill_ops.py."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it/scripts/skill_ops.py"
LINT_SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it/scripts/lint_skill.py"
SKILLING_IT_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it"
BIGXTHA_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-bigxtha-plugin"

sys.dont_write_bytecode = True
_ops_spec = importlib.util.spec_from_file_location("skill_ops", SCRIPT)
assert _ops_spec and _ops_spec.loader
skill_ops_mod = importlib.util.module_from_spec(_ops_spec)
_ops_spec.loader.exec_module(skill_ops_mod)


def run_ops_subprocess(
    *args: str,
    stdin_text: str | None = None,
    script: Path = SCRIPT,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )


def run_ops(
    *args: str,
    stdin_text: str | None = None,
    script: Path = SCRIPT,
) -> subprocess.CompletedProcess[str]:
    if script != SCRIPT or stdin_text is not None:
        return run_ops_subprocess(*args, stdin_text=stdin_text, script=script)
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            rc = int(skill_ops_mod.main(list(args)))
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return subprocess.CompletedProcess(
        [sys.executable, str(script), *args], rc, stdout.getvalue(), stderr.getvalue()
    )


def inspect_digests(target: Path) -> dict[str, str | None]:
    proc = run_ops("inspect", str(target), "--root", str(target.parent))
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)["digests"]


def run_lint(*args: str) -> subprocess.CompletedProcess[str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            rc = int(skill_ops_mod.lint_mod.main(list(args)))
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return subprocess.CompletedProcess(
        [sys.executable, str(LINT_SCRIPT), *args], rc, stdout.getvalue(), stderr.getvalue()
    )


class TestSkillOpsSchema(unittest.TestCase):
    def test_describe_schema_exposes_write_contract(self) -> None:
        proc = run_ops_subprocess("--describe-schema")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        schema = json.loads(proc.stdout)
        self.assertEqual(schema["tool"], "skill_ops")
        self.assertEqual(schema["operations"], ["inspect", "init", "upsert-metadata"])
        self.assertEqual(
            schema["request_input_modes"]["accepted"],
            ["file_path", "stdin_dash", "inline_json"],
        )
        invariants = schema["write_mode_invariants"]
        self.assertEqual(schema["payload_schemas"]["upsert-metadata"]["required"], ["expected_digests"])
        self.assertEqual(invariants["optimistic_concurrency"]["field"], "expected_digests")
        self.assertEqual(invariants["optimistic_concurrency"]["hash_algorithm"], "sha256_raw_bytes")
        self.assertEqual(invariants["optimistic_concurrency"]["required_keys"], ["SKILL.md", "agents/openai.yaml"])
        self.assertEqual(invariants["optimistic_concurrency"]["nullable_keys"], ["agents/openai.yaml"])
        self.assertTrue(invariants["atomic_writes"])
        self.assertTrue(invariants["no_overwrite_init"])
        self.assertTrue(invariants["pre_commit_full_lint"])
        self.assertTrue(invariants["preserve_skill_body_bytes_on_upsert"])
        self.assertTrue(invariants["preserve_file_mode"])
        self.assertIn("explicit_only", invariants["posture_parity"])
        self.assertIn("changed_paths", schema["receipt_fields"])
        self.assertIn("digests", schema["receipt_fields"])
        self.assertIn("lint_schema", schema)


class TestSkillOpsInitAndUpsert(unittest.TestCase):
    def test_init_inline_json_dry_run_write_and_permissions(self) -> None:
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

            # Real write succeeds, sets readable non-0600 permissions, and passes lint_skill.py
            real = run_ops("init", str(target), "--request", inline, "--host", "all", "--root", str(root))
            self.assertEqual(real.returncode, 0, real.stderr)
            res = json.loads(real.stdout)
            self.assertTrue(res["ok"])
            self.assertFalse(res["dry_run"])
            self.assertEqual(res["changed_paths"], ["SKILL.md", "agents/openai.yaml"])
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertTrue((target / "agents/openai.yaml").is_file())

            skill_mode = stat.S_IMODE(os.stat(target / "SKILL.md").st_mode)
            openai_mode = stat.S_IMODE(os.stat(target / "agents/openai.yaml").st_mode)
            cur_umask = os.umask(0)
            os.umask(cur_umask)
            expected_new_mode = 0o666 & ~cur_umask
            self.assertEqual(skill_mode, expected_new_mode)
            self.assertEqual(openai_mode, expected_new_mode)

            # Preserves explicit mode across upsert-metadata
            os.chmod(target / "agents/openai.yaml", 0o644)
            up = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({
                    "expected_digests": res["digests"],
                    "openai": {"interface": {"short_description": "Updated short description"}},
                }),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(up.returncode, 0, up.stderr)
            self.assertEqual(stat.S_IMODE(os.stat(target / "agents/openai.yaml").st_mode), 0o644)

            lint_proc = run_lint(str(target), "--host", "all", "--json")
            self.assertEqual(lint_proc.returncode, 0, lint_proc.stdout)

            # Second init refuses to overwrite
            again = run_ops("init", str(target), "--request", inline, "--host", "all", "--root", str(root))
            self.assertEqual(again.returncode, 1)
            err = json.loads(again.stderr)
            self.assertEqual(err["error"]["code"], "target_already_exists")

    def test_init_validates_against_destination_package_layout(self) -> None:
        """init body linking to an existing sibling skill inside the same plugin succeeds."""
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "plugin"
            (plugin / ".claude-plugin").mkdir(parents=True)
            (plugin / ".claude-plugin/plugin.json").write_text('{"name":"demo"}\n', encoding="utf-8")
            sibling = plugin / "skills/existing-skill"
            (sibling / "references").mkdir(parents=True)
            (sibling / "SKILL.md").write_text("---\nname: existing-skill\ndescription: Existing.\n---\n", encoding="utf-8")
            (sibling / "references/guide.md").write_text("# Guide\n", encoding="utf-8")

            target = plugin / "skills/new-skill"
            payload = {
                "description": "Uses sibling shared reference cleanly.",
                "body": "# New Skill\n\nRead [guide](../existing-skill/references/guide.md).\n",
                "openai": {
                    "interface": {
                        "display_name": "New Skill",
                        "short_description": "Use sibling reference",
                        "default_prompt": "Use $new-skill.",
                    }
                },
            }
            dry = run_ops("init", str(target), "--request", json.dumps(payload), "--host", "all", "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            real = run_ops("init", str(target), "--request", json.dumps(payload), "--host", "all")
            self.assertEqual(real.returncode, 0, real.stderr)
            self.assertEqual(run_lint(str(target), "--host", "all", "--json").returncode, 0)

    def test_init_rolls_back_completely_when_second_destination_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "partial-guard"
            # Block agents/openai.yaml with a directory at agents/openai.yaml so preflight catches it
            (target / "agents/openai.yaml").mkdir(parents=True)
            payload = {
                "description": "Tests rollback on blocked adapter.",
                "openai": {
                    "interface": {
                        "display_name": "Partial Guard",
                        "short_description": "Test rollback",
                        "default_prompt": "Use $partial-guard.",
                    }
                },
            }
            proc = run_ops("init", str(target), "--request", json.dumps(payload), "--host", "all", "--root", str(root))
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse((target / "SKILL.md").exists())

    def test_init_rolls_back_when_tmp_unlink_fails_after_link_succeeds(self) -> None:
        """Inject an OSError on temp-file unlink right after os.link succeeds; SKILL.md must be rolled back."""
        import importlib.util
        from unittest import mock

        spec = importlib.util.spec_from_file_location("skill_ops_rollback_test", SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "unlink-fail"
            payload = {
                "description": "Tests rollback on post-link temp cleanup failure.",
                "openai": {
                    "interface": {
                        "display_name": "Unlink Fail",
                        "short_description": "Test post-link rollback",
                        "default_prompt": "Use $unlink-fail.",
                    }
                },
            }
            real_unlink = os.unlink
            failed_once = {"done": False}

            def flaky_unlink(p):
                if not failed_once["done"] and ".skill-ops-" in str(p):
                    failed_once["done"] = True
                    raise OSError("injected cleanup failure")
                return real_unlink(p)

            with mock.patch("os.unlink", side_effect=flaky_unlink):
                with self.assertRaises(mod.OpsError) as ctx:
                    mod.cmd_init(str(target), json.dumps(payload), "all", str(root), False)
            self.assertEqual(ctx.exception.code, "io_error")
            self.assertFalse((target / "SKILL.md").exists())
            self.assertFalse((target / "agents/openai.yaml").exists())

    def test_upsert_requires_complete_well_formed_digests_even_for_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "pair"
            target.mkdir()
            original = b"---\nname: pair\ndescription: Original.\n---\n"
            (target / "SKILL.md").write_bytes(original)
            digests = inspect_digests(target)
            invalid = [
                {},
                {"expected_digests": None},
                {"expected_digests": {}},
                {"expected_digests": {"SKILL.md": digests["SKILL.md"]}},
                {"expected_digests": {"agents/openai.yaml": None}},
                {"expected_digests": {**digests, "extra": None}},
                {"expected_digests": {**digests, "SKILL.md": None}},
                {"expected_digests": {**digests, "SKILL.md": "a" * 63}},
                {"expected_digests": {**digests, "agents/openai.yaml": "z" * 64}},
                {"expected_digests": {**digests, "agents/openai.yaml": False}},
            ]
            for fields in invalid:
                request = json.dumps({**fields, "frontmatter": {"description": "Changed."}})
                for flags in (("--dry-run",), ()):
                    with self.subTest(fields=fields, flags=flags):
                        proc = run_ops("upsert-metadata", str(target), "--request", request, "--host", "portable", *flags)
                        self.assertEqual(proc.returncode, 1, proc.stderr)
                        self.assertEqual(json.loads(proc.stderr)["error"]["code"], "invalid_payload")
                        self.assertEqual((target / "SKILL.md").read_bytes(), original)
                        self.assertFalse((target / "agents").exists())

    def test_upsert_checks_body_and_adapter_drift_after_inspect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "drift"
            target.mkdir()
            skill = target / "SKILL.md"
            skill.write_bytes(b"---\nname: drift\ndescription: Original.\n---\n# Drift\n")
            adapter = target / "agents/openai.yaml"
            digests = inspect_digests(target)
            request = json.dumps({"expected_digests": digests, "frontmatter": {"description": "Updated."}})
            args = ("upsert-metadata", str(target), "--request", request, "--host", "portable")
            preview = run_ops(*args, "--dry-run")
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertEqual(json.loads(preview.stdout)["changed_paths"], ["SKILL.md"])
            self.assertEqual(inspect_digests(target), digests)

            adapter.parent.mkdir()
            adapter.write_bytes(b'interface:\n  display_name: "New Adapter"\n')
            for changed_file in ("agents/openai.yaml", "SKILL.md"):
                if changed_file == "SKILL.md":
                    adapter.unlink()
                    skill.write_bytes(skill.read_bytes() + b"Concurrent body edit.\n")
                current = inspect_digests(target)
                for flags in (("--dry-run",), ()):
                    with self.subTest(changed_file=changed_file, flags=flags):
                        proc = run_ops(*args, *flags)
                        self.assertEqual(proc.returncode, 1, proc.stderr)
                        error = json.loads(proc.stderr)["error"]
                        self.assertEqual(error["code"], "conflict_digest_mismatch")
                        self.assertEqual(error["details"], {
                            "file": changed_file, "expected": digests[changed_file], "actual": current[changed_file],
                        })
                        self.assertEqual(inspect_digests(target), current)

    def test_concurrent_upserts_across_different_tmpdirs_never_lose_updates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "tmpdir-race"
            init_payload = {
                "description": "Tests cross-TMPDIR lock identity.",
                "openai": {
                    "interface": {
                        "display_name": "Tmpdir Race",
                        "short_description": "Initial",
                        "default_prompt": "Use $tmpdir-race.",
                    }
                },
            }
            self.assertEqual(
                run_ops("init", str(target), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root)).returncode,
                0,
            )
            digests = inspect_digests(target)
            tmp_a = root / "tmp_a"
            tmp_b = root / "tmp_b"
            tmp_a.mkdir()
            tmp_b.mkdir()

            def run_with_tmpdir(td: Path, label: str):
                env = {**os.environ, "TMPDIR": str(td)}
                return subprocess.run(
                    [
                        sys.executable, str(SCRIPT), "upsert-metadata", str(target),
                        "--request", json.dumps({"expected_digests": digests, "openai": {"interface": {"short_description": label}}}),
                        "--host", "all", "--root", str(root),
                    ],
                    capture_output=True, text=True, check=False, env=env,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(run_with_tmpdir, tmp_a, "Edit A")
                f2 = pool.submit(run_with_tmpdir, tmp_b, "Edit B")
                results = [f1.result(), f2.result()]
            self.assertEqual(sorted(r.returncode for r in results), [0, 1])
            failed = [r for r in results if r.returncode == 1][0]
            self.assertEqual(json.loads(failed.stderr)["error"]["code"], "conflict_digest_mismatch")

    def test_unicode_escape_and_stdin_idempotency_and_paired_posture_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "unicode-skill"
            (target / "agents").mkdir(parents=True)
            (target / "SKILL.md").write_text("---\nname: unicode-skill\ndescription: Unicode test.\n---\n# Unicode\n", encoding="utf-8")
            # Write YAML with \U0001F600 escape in default_prompt
            (target / "agents/openai.yaml").write_text(
                'interface:\n'
                '  display_name: "Unicode Skill"\n'
                '  short_description: "Initial"\n'
                '  default_prompt: "Show \\U0001F600"\n\n'
                'policy:\n'
                '  allow_implicit_invocation: true\n'
                '  invocation_posture: implicit\n'
                '  side_effects: []\n',
                encoding="utf-8",
            )
            # Update via stdin (-), upgrading posture to explicit_only + updating short_description
            req = {
                "expected_digests": inspect_digests(target),
                "invocation_posture": "explicit_only",
                "side_effects": ["external_write"],
                "openai": {"interface": {"short_description": "Updated"}},
            }
            p_up = run_ops(
                "upsert-metadata", str(target), "--request", "-", "--host", "all", "--root", str(root),
                stdin_text=json.dumps(req),
            )
            self.assertEqual(p_up.returncode, 0, p_up.stderr)
            openai_after = (target / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn("Show 😀", openai_after)
            self.assertNotIn("U0001F600", openai_after)
            self.assertIn("disable-model-invocation: true", (target / "SKILL.md").read_text(encoding="utf-8"))

            # Idempotent re-run reports changed_paths == []
            req["expected_digests"] = json.loads(p_up.stdout)["digests"]
            p_idem = run_ops(
                "upsert-metadata", str(target), "--request", json.dumps(req), "--host", "all", "--root", str(root),
            )
            self.assertEqual(p_idem.returncode, 0, p_idem.stderr)
            self.assertEqual(json.loads(p_idem.stdout)["changed_paths"], [])

    def test_absolute_link_rejected_in_dry_run_and_init_allows_ref_backlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Absolute link to own SKILL.md must fail in BOTH dry-run and apply
            target = root / "abs-link"
            target.mkdir()
            abs_skill_path = str((target / "SKILL.md").resolve())
            (target / "SKILL.md").write_text(
                f"---\nname: abs-link\ndescription: Abs link test.\n---\nSee [self]({abs_skill_path}).\n",
                encoding="utf-8",
            )
            dry = run_ops(
                "upsert-metadata", str(target),
                "--request", json.dumps({"expected_digests": inspect_digests(target), "frontmatter": {"description": "New desc."}}),
                "--host", "portable", "--root", str(root), "--dry-run",
            )
            self.assertEqual(dry.returncode, 1)
            self.assertEqual(json.loads(dry.stderr)["error"]["code"], "validation_failed")

            # 2) init with an existing reference linking back to proposed SKILL.md succeeds
            backlink_dir = root / "backlink-skill"
            (backlink_dir / "references").mkdir(parents=True)
            (backlink_dir / "references/guide.md").write_text("Back to [entry](../SKILL.md).\n", encoding="utf-8")
            p_init = run_ops(
                "init", str(backlink_dir),
                "--request", json.dumps({"description": "Backlink skill.", "body": "# Backlink\n\nSee [guide](references/guide.md).\n"}),
                "--host", "portable", "--root", str(root),
            )
            self.assertEqual(p_init.returncode, 0, p_init.stderr)

    def test_frontmatter_only_update_succeeds_without_adapter_and_corrupt_yaml_returns_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Frontmatter-only description update on portable skill succeeds even under default --host all
            p_dir = root / "no-adapter"
            run_ops("init", str(p_dir), "--request", json.dumps({"description": "Old."}), "--host", "portable", "--root", str(root))
            up = run_ops(
                "upsert-metadata", str(p_dir),
                "--request", json.dumps({"expected_digests": inspect_digests(p_dir), "frontmatter": {"description": "New description."}}),
                "--host", "all", "--root", str(root),
            )
            self.assertEqual(up.returncode, 0, up.stderr)

            # Duplicate YAML key in SKILL.md: inspect returns structured JSON (no traceback)
            dup_dir = root / "dup-keys"
            dup_dir.mkdir()
            (dup_dir / "SKILL.md").write_text("---\nname: dup-keys\nname: dup-keys\ndescription: Dup.\n---\n", encoding="utf-8")
            insp = run_ops("inspect", str(dup_dir), "--host", "portable", "--root", str(root))
            self.assertEqual(insp.returncode, 0, insp.stderr)
            insp_data = json.loads(insp.stdout)
            self.assertFalse(insp_data["lint"]["ok"])

            # List-valued agents/openai.yaml: upsert-metadata returns structured JSON error (no traceback)
            list_dir = root / "list-adapter"
            (list_dir / "agents").mkdir(parents=True)
            (list_dir / "SKILL.md").write_text("---\nname: list-adapter\ndescription: List adapter.\n---\n", encoding="utf-8")
            (list_dir / "agents/openai.yaml").write_text("- item1\n- item2\n", encoding="utf-8")
            bad_up = run_ops(
                "upsert-metadata", str(list_dir),
                "--request", json.dumps({"expected_digests": inspect_digests(list_dir), "frontmatter": {"description": "Updated."}}),
                "--host", "all", "--root", str(root),
            )
            self.assertEqual(bad_up.returncode, 1)
            self.assertEqual(json.loads(bad_up.stderr)["error"]["code"], "validation_failed")

            # Invalid UTF-8 in SKILL.md frontmatter: inspect returns structured JSON (no traceback)
            bad_utf8_dir = root / "bad-utf8"
            bad_utf8_dir.mkdir()
            (bad_utf8_dir / "SKILL.md").write_bytes(b"---\nname: bad-utf8\ndescription: \xff\xfe\n---\n")
            insp_utf8 = run_ops("inspect", str(bad_utf8_dir), "--host", "portable", "--root", str(root))
            self.assertEqual(insp_utf8.returncode, 0, insp_utf8.stderr)
            self.assertFalse(json.loads(insp_utf8.stdout)["lint"]["ok"])

            # Existing list-valued policy ([false]) + side_effects update -> structured JSON error (no TypeError)
            list_pol_dir = root / "list-policy"
            (list_pol_dir / "agents").mkdir(parents=True)
            (list_pol_dir / "SKILL.md").write_text("---\nname: list-policy\ndescription: List policy.\n---\n", encoding="utf-8")
            (list_pol_dir / "agents/openai.yaml").write_text(
                'interface:\n  display_name: "LP"\n  short_description: "LP"\n  default_prompt: "LP"\npolicy: [false]\n',
                encoding="utf-8",
            )
            bad_pol = run_ops(
                "upsert-metadata", str(list_pol_dir),
                "--request", json.dumps({"expected_digests": inspect_digests(list_pol_dir), "side_effects": ["external_write"]}),
                "--host", "all", "--root", str(root),
            )
            self.assertEqual(bad_pol.returncode, 1)
            self.assertEqual(json.loads(bad_pol.stderr)["error"]["code"], "validation_failed")

    def test_yaml_control_and_line_separator_escapes_and_explicit_root_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) \x7F (DEL), \N, \L, \P in existing prompt must round-trip cleanly through both Python & Ruby
            target = root / "escape-skill"
            (target / "agents").mkdir(parents=True)
            (target / "SKILL.md").write_text("---\nname: escape-skill\ndescription: Escape test.\n---\n", encoding="utf-8")
            (target / "agents/openai.yaml").write_text(
                'interface:\n'
                '  display_name: "Escape Skill"\n'
                '  short_description: "Before"\n'
                '  default_prompt: "A\\x7FB\\NC\\LD\\PE"\n\n'
                'policy:\n'
                '  allow_implicit_invocation: true\n'
                '  invocation_posture: implicit\n'
                '  side_effects: []\n',
                encoding="utf-8",
            )
            up = run_ops(
                "upsert-metadata", str(target),
                "--request", json.dumps({
                    "expected_digests": inspect_digests(target),
                    "openai": {"interface": {"short_description": "After"}},
                }),
                "--host", "all", "--root", str(root),
            )
            self.assertEqual(up.returncode, 0, up.stderr)
            raw_after = (target / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertNotIn("\x7f", raw_after)
            self.assertNotIn("\u2028", raw_after)
            self.assertNotIn("\u2029", raw_after)
            if shutil.which("ruby"):
                rb = subprocess.run(
                    [
                        "ruby", "-ryaml", "-e",
                        "d = YAML.safe_load(File.read(ARGV[0]), aliases: false); "
                        "raise 'bad' unless d['interface']['default_prompt'] == \"A\\x7FB\\u0085C\\u2028D\\u2029E\"",
                        str(target / "agents/openai.yaml"),
                    ],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(rb.returncode, 0, rb.stderr)

            # 2) Explicit --root shared file link succeeds identically in both --dry-run and apply
            shared_doc = root / "shared.md"
            shared_doc.write_text("# Shared\n", encoding="utf-8")
            custom_skill = root / "nested/custom-skill"
            (custom_skill / "references").mkdir(parents=True)
            (custom_skill / "references/guide.md").write_text(
                "Back to [entry](../SKILL.md) and [shared](../../../shared.md).\n",
                encoding="utf-8",
            )
            req = json.dumps({"description": "Custom root skill.", "body": "Read [guide](references/guide.md).\n"})
            dry = run_ops("init", str(custom_skill), "--request", req, "--host", "portable", "--root", str(root), "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            real = run_ops("init", str(custom_skill), "--request", req, "--host", "portable", "--root", str(root))
            self.assertEqual(real.returncode, 0, real.stderr)

    def test_case_insensitive_path_spellings_share_same_directory_lock(self) -> None:
        if sys.platform != "darwin":
            return
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg_upper = root / "Package"
            pkg_upper.mkdir()
            target_upper = pkg_upper / "case-skill"
            target_lower = root / "package/case-skill"
            init_payload = {
                "description": "Case lock test.",
                "openai": {
                    "interface": {
                        "display_name": "Case Skill",
                        "short_description": "Init",
                        "default_prompt": "Use $case-skill.",
                    }
                },
            }
            self.assertEqual(
                run_ops("init", str(target_upper), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root)).returncode,
                0,
            )
            # Only run contention check when filesystem is case-insensitive
            if not target_lower.exists():
                return
            digests = inspect_digests(target_upper)
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(
                    run_ops_subprocess, "upsert-metadata", str(target_upper),
                    "--request", json.dumps({"expected_digests": digests, "openai": {"interface": {"short_description": "Upper"}}}),
                    "--host", "all", "--root", str(root),
                )
                f2 = pool.submit(
                    run_ops_subprocess, "upsert-metadata", str(target_lower),
                    "--request", json.dumps({"expected_digests": digests, "openai": {"interface": {"short_description": "Lower"}}}),
                    "--host", "all", "--root", str(root),
                )
                results = [f1.result(), f2.result()]
            self.assertEqual(sorted(r.returncode for r in results), [0, 1])
            failed = [r for r in results if r.returncode == 1][0]
            self.assertEqual(json.loads(failed.stderr)["error"]["code"], "conflict_digest_mismatch")

    def test_concurrent_upserts_and_inits_never_lose_updates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "race-skill"
            init_payload = {
                "description": "Tests concurrent init and upsert locking.",
                "openai": {
                    "interface": {
                        "display_name": "Race Skill",
                        "short_description": "Test locking",
                        "default_prompt": "Use $race-skill.",
                    }
                },
            }

            # Two concurrent inits: exactly one succeeds, one fails with target_already_exists
            with ThreadPoolExecutor(max_workers=2) as pool:
                futs = [
                    pool.submit(
                        run_ops_subprocess, "init", str(target), "--request", json.dumps(init_payload),
                        "--host", "all", "--root", str(root),
                    )
                    for _ in range(2)
                ]
                init_results = [f.result() for f in futs]
            codes = sorted(r.returncode for r in init_results)
            self.assertEqual(codes, [0, 1])
            failed_init = [r for r in init_results if r.returncode == 1][0]
            self.assertEqual(json.loads(failed_init.stderr)["error"]["code"], "target_already_exists")

            # Two concurrent upserts with the SAME expected_digests: exactly one succeeds, one conflicts
            digests = inspect_digests(target)
            req1 = json.dumps({
                "expected_digests": digests,
                "openai": {"interface": {"short_description": "Edit A"}},
            })
            req2 = json.dumps({
                "expected_digests": digests,
                "openai": {"interface": {"short_description": "Edit B"}},
            })
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(
                    run_ops_subprocess, "upsert-metadata", str(target), "--request", req1,
                    "--host", "all", "--root", str(root),
                )
                f2 = pool.submit(
                    run_ops_subprocess, "upsert-metadata", str(target), "--request", req2,
                    "--host", "all", "--root", str(root),
                )
                up_results = [f1.result(), f2.result()]
            self.assertEqual(sorted(r.returncode for r in up_results), [0, 1])
            failed_up = [r for r in up_results if r.returncode == 1][0]
            self.assertEqual(json.loads(failed_up.stderr)["error"]["code"], "conflict_digest_mismatch")

    def test_dry_run_and_apply_parity_on_broken_existing_body_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "broken-body"
            (target / "agents").mkdir(parents=True)
            orig_skill = (
                "---\nname: broken-body\ndescription: Has broken link.\n---\n"
                "# Broken Body\n\nSee [missing](references/missing.md).\n"
            )
            orig_openai = (
                'interface:\n  display_name: "Broken Body"\n  short_description: "Broken"\n'
                '  default_prompt: "Use $broken-body."\n\n'
                "policy:\n  allow_implicit_invocation: true\n  invocation_posture: implicit\n  side_effects: []\n"
            )
            (target / "SKILL.md").write_text(orig_skill, encoding="utf-8")
            (target / "agents/openai.yaml").write_text(orig_openai, encoding="utf-8")

            req = json.dumps({
                "expected_digests": inspect_digests(target),
                "openai": {"interface": {"short_description": "Changed"}},
            })
            dry = run_ops("upsert-metadata", str(target), "--request", req, "--host", "all", "--root", str(root), "--dry-run")
            self.assertEqual(dry.returncode, 1)
            self.assertEqual(json.loads(dry.stderr)["error"]["code"], "validation_failed")

            apply = run_ops("upsert-metadata", str(target), "--request", req, "--host", "all", "--root", str(root))
            self.assertEqual(apply.returncode, 1)
            self.assertEqual(json.loads(apply.stderr)["error"]["code"], "validation_failed")
            # Disk must remain untouched
            self.assertEqual((target / "SKILL.md").read_text(encoding="utf-8"), orig_skill)
            self.assertEqual((target / "agents/openai.yaml").read_text(encoding="utf-8"), orig_openai)

    def test_malformed_openai_policy_cannot_erase_existing_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "policy-keep"
            init_payload = {
                "description": "Keeps policy intact on malformed patch.",
                "invocation_posture": "selective_implicit",
                "side_effects": ["external_write", "git_remote"],
                "openai": {
                    "interface": {
                        "display_name": "Policy Keep",
                        "short_description": "Keep policy intact",
                        "default_prompt": "Use $policy-keep.",
                    }
                },
            }
            self.assertEqual(
                run_ops("init", str(target), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root)).returncode,
                0,
            )
            before_openai = (target / "agents/openai.yaml").read_bytes()

            bad = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"expected_digests": inspect_digests(target), "openai": {"policy": "explicit_only"}}),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(json.loads(bad.stderr)["error"]["code"], "invalid_payload")
            self.assertEqual((target / "agents/openai.yaml").read_bytes(), before_openai)

    def test_upsert_without_adapter_rejects_dropping_openai_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "portable-only"
            init_proc = run_ops(
                "init",
                str(target),
                "--request",
                json.dumps({"description": "Portable only skill."}),
                "--host",
                "portable",
                "--root",
                str(root),
            )
            self.assertEqual(init_proc.returncode, 0, init_proc.stderr)

            # Passing explicit_only + side_effects with --host all when no agents/openai.yaml exists must fail closed
            res = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({
                    "expected_digests": json.loads(init_proc.stdout)["digests"],
                    "invocation_posture": "explicit_only",
                    "side_effects": ["external_write"],
                }),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(res.returncode, 1)
            self.assertEqual(json.loads(res.stderr)["error"]["code"], "invalid_payload")

    def test_crlf_raw_byte_digests_and_body_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "crlf-skill"
            target.mkdir()
            raw_skill = (
                b"---\r\nname: crlf-skill\r\ndescription: CRLF skill.\r\n---\r\n"
                b"# CRLF Skill\r\n\r\nPreserve CRLF body.\r\n"
            )
            (target / "SKILL.md").write_bytes(raw_skill)
            expected_raw_sha = hashlib.sha256(raw_skill).hexdigest()

            insp = json.loads(run_ops("inspect", str(target), "--host", "portable", "--root", str(root)).stdout)
            self.assertEqual(insp["digests"], {"SKILL.md": expected_raw_sha, "agents/openai.yaml": None})

            up = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({
                    "expected_digests": insp["digests"],
                    "frontmatter": {"description": "Updated CRLF skill."},
                }),
                "--host",
                "portable",
                "--root",
                str(root),
            )
            self.assertEqual(up.returncode, 0, up.stderr)
            updated_bytes = (target / "SKILL.md").read_bytes()
            self.assertTrue(updated_bytes.endswith(b"# CRLF Skill\r\n\r\nPreserve CRLF body.\r\n"))
            self.assertEqual(json.loads(up.stdout)["digests"]["SKILL.md"], hashlib.sha256(updated_bytes).hexdigest())

    def test_yaml_roundtrip_python_and_ruby_including_nested_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "yaml-edge"
            init_payload = {
                "description": "Handles YAML edge cases cleanly.",
                "frontmatter": {
                    "compatibility": "@acme/sdk >= 1.0",
                    "metadata": {"0123": "true", "env": "yes"},
                },
                "openai": {
                    "interface": {
                        "display_name": "YAML Edge",
                        "short_description": "Handle YAML edge cases",
                        "default_prompt": "Use $yaml-edge.",
                    },
                    "dependencies": {
                        "tools": [{"type": "mcp", "value": "example-server"}],
                    },
                },
            }
            p_init = run_ops("init", str(target), "--request", json.dumps(init_payload), "--host", "all", "--root", str(root))
            self.assertEqual(p_init.returncode, 0, p_init.stderr)

            # Unrelated interface update must preserve nested dependencies.tools
            p_up = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({
                    "expected_digests": json.loads(p_init.stdout)["digests"],
                    "openai": {"interface": {"short_description": "Still keeps dependencies"}},
                }),
                "--host",
                "all",
                "--root",
                str(root),
            )
            self.assertEqual(p_up.returncode, 0, p_up.stderr)
            self.assertEqual(run_lint(str(target), "--host", "all", "--json").returncode, 0)

            # Ruby YAML.safe_load must parse both files cleanly and preserve exact string types
            if shutil.which("ruby"):
                ruby_check = subprocess.run(
                    [
                        "ruby", "-ryaml", "-e",
                        (
                            "skill = File.read(ARGV[0]); fm = skill[/\\A---\\s*\\n(.*?)\\n---\\s*\\n/m, 1]; "
                            "d = YAML.safe_load(fm, aliases: false); "
                            "raise 'bad compat' unless d['compatibility'] == '@acme/sdk >= 1.0'; "
                            "raise 'bad key 0123' unless d['metadata']['0123'] == 'true'; "
                            "raise 'bad val env' unless d['metadata']['env'] == 'yes'; "
                            "oa = YAML.safe_load(File.read(ARGV[1]), aliases: false); "
                            "raise 'lost tools' unless oa['dependencies']['tools'][0]['value'] == 'example-server'"
                        ),
                        str(target / "SKILL.md"),
                        str(target / "agents/openai.yaml"),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(ruby_check.returncode, 0, ruby_check.stderr)

    def test_structured_error_envelopes_for_bad_cli_and_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "err-skill"
            run_ops("init", str(target), "--request", json.dumps({"description": "Err skill."}), "--host", "portable", "--root", str(root))

            # Missing --request -> structured JSON error on stderr (no argparse prose)
            miss_req = run_ops("upsert-metadata", str(target))
            self.assertEqual(miss_req.returncode, 2)
            self.assertEqual(json.loads(miss_req.stderr)["error"]["code"], "invalid_argument")

            # Misspelled expected_digest -> rejected as unknown key (not silently ignored)
            typo = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"expected_digest": {"SKILL.md": "abc"}, "frontmatter": {"description": "Changed"}}),
                "--host",
                "portable",
                "--root",
                str(root),
            )
            self.assertEqual(typo.returncode, 1)
            self.assertEqual(json.loads(typo.stderr)["error"]["code"], "invalid_payload")

            # List-valued invocation_posture -> structured invalid_payload (no TypeError traceback)
            bad_type = run_ops(
                "upsert-metadata",
                str(target),
                "--request",
                json.dumps({"expected_digests": inspect_digests(target), "invocation_posture": ["explicit_only"]}),
                "--host",
                "portable",
                "--root",
                str(root),
            )
            self.assertEqual(bad_type.returncode, 1)
            self.assertEqual(json.loads(bad_type.stderr)["error"]["code"], "invalid_payload")

    def test_path_containment_rejects_traversal_and_escaping_symlinks_with_and_without_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            plugin = base / "plugin"
            (plugin / ".claude-plugin").mkdir(parents=True)
            (plugin / ".claude-plugin/plugin.json").write_text('{"name":"demo"}\n', encoding="utf-8")
            (plugin / "skills").mkdir(parents=True)
            outside = base / "outside"
            outside_skill = outside / "escaped-skill"
            outside_skill.mkdir(parents=True)
            (outside_skill / "SKILL.md").write_text("---\nname: escaped-skill\ndescription: Outside.\n---\n", encoding="utf-8")

            # Traversal rejected
            p_trav = run_ops(
                "init",
                str(plugin / "skills/../../outside/evil-skill"),
                "--request",
                json.dumps({"description": "Should be rejected."}),
                "--host",
                "portable",
            )
            self.assertEqual(p_trav.returncode, 2)
            self.assertEqual(json.loads(p_trav.stderr)["error"]["code"], "path_escapes_root")

            # Symlink inside plugin/skills pointing outside plugin MUST be rejected even WITHOUT --root
            link_path = plugin / "skills/escaped-skill"
            link_path.symlink_to(outside_skill)
            p_sym_no_root = run_ops("inspect", str(link_path), "--host", "portable")
            self.assertEqual(p_sym_no_root.returncode, 2)
            self.assertEqual(json.loads(p_sym_no_root.stderr)["error"]["code"], "path_escapes_root")

            p_sym_with_root = run_ops("inspect", str(link_path), "--host", "portable", "--root", str(plugin))
            self.assertEqual(p_sym_with_root.returncode, 2)
            self.assertEqual(json.loads(p_sym_with_root.stderr)["error"]["code"], "path_escapes_root")

    def test_readonly_commands_do_not_create_pycache_beside_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cold_dir = Path(tmp) / "cold-scripts"
            cold_dir.mkdir()
            shutil.copy2(SCRIPT, cold_dir / "skill_ops.py")
            shutil.copy2(LINT_SCRIPT, cold_dir / "lint_skill.py")

            proc = run_ops("--describe-schema", script=cold_dir / "skill_ops.py")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse((cold_dir / "__pycache__").exists())

            proc2 = run_ops("inspect", str(SKILLING_IT_DIR), "--host", "all", script=cold_dir / "skill_ops.py")
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertFalse((cold_dir / "__pycache__").exists())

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
