#!/usr/bin/env python3
"""Offline unit tests for plugins/v1tamins/skills/v1-bigxtha-plugin/scripts/plugin_inventory.py."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-bigxtha-plugin/scripts/plugin_inventory.py"
PLUGIN_ROOT = REPO_ROOT / "plugins/v1tamins"

sys.dont_write_bytecode = True
_inv_spec = importlib.util.spec_from_file_location("plugin_inventory", SCRIPT)
assert _inv_spec and _inv_spec.loader
plugin_inventory_mod = importlib.util.module_from_spec(_inv_spec)
_inv_spec.loader.exec_module(plugin_inventory_mod)


def run_inv_subprocess(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_inv(*args: str) -> subprocess.CompletedProcess[str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            rc = int(plugin_inventory_mod.main(list(args)))
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return subprocess.CompletedProcess(
        [sys.executable, str(SCRIPT), *args], rc, stdout.getvalue(), stderr.getvalue()
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestPluginInventory(unittest.TestCase):
    def test_describe_schema(self) -> None:
        proc = run_inv_subprocess("--describe-schema")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        schema = json.loads(proc.stdout)
        self.assertEqual(schema["tool"], "plugin_inventory")
        self.assertTrue(schema["read_only"])
        self.assertFalse(schema["executes_inspected_scripts"])
        self.assertIn("load_tier_totals", schema["output_sections"])
        self.assertIn("read_write_parity", schema["output_sections"])
        self.assertIn("static_scan_scope", schema)

    def test_yaml_parsing_complete_file_accounting_and_cli_schema_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "plugins/sample"
            write_text(root / "AGENTS.md", "# Repo Rules\nKeep it small.\n")
            write_text(plugin / ".claude-plugin/plugin.json", '{"name": "sample"}\n')
            write_text(plugin / "scripts/resolve-skill-root.sh", "#!/usr/bin/env bash\necho ok\n")

            write_text(plugin / "scripts/tool.sh", "#!/bin/sh\n")
            # Skill A: folded description (>-), singular reference/ dir, root script, validator without writer
            write_text(
                plugin / "skills/alpha/SKILL.md",
                (
                    "---\n"
                    "name: alpha\n"
                    "description: >-\n"
                    "  Validates alpha artifacts thoroughly across all branches.\n"
                    "---\n"
                    "# Alpha\n\n"
                    '```bash\n"${PLUGIN_ROOT:?}/scripts/resolve-skill-root.sh" alpha scripts/check_alpha.py\n```\n'
                    "Run $CLAUDE_PLUGIN_ROOT/scripts/tool.sh.\n"
                    "Read [shared.md](references/shared.md), load `reference/extra.md`,\n"
                    "run [check_alpha.py](scripts/check_alpha.py), and run `./generate.sh`.\n"
                ),
            )
            write_text(plugin / "skills/alpha/references/shared.md", "# Shared\n\nContract.\n")
            write_text(plugin / "skills/alpha/reference/extra.md", "# Extra\n\nSingular dir.\n")
            write_text(plugin / "skills/alpha/references/orphan.md", "# Orphan\n\nUnmatched.\n")
            write_text(plugin / "skills/alpha/generate.sh", "#!/usr/bin/env bash\necho gen\n")
            write_text(
                plugin / "skills/alpha/scripts/check_alpha.py",
                (
                    "#!/usr/bin/env python3\n"
                    "import helper_mod\n"
                    "def describe_schema():\n"
                    "    return {}\n"
                    "def validate_alpha():\n"
                    "    return 'validation_error'\n"
                ),
            )
            write_text(plugin / "skills/alpha/scripts/helper_mod.py", "X = 1\n")

            # Skill B: inline comment on disable-model-invocation AND flow-style policy mapping
            write_text(
                plugin / "skills/beta/SKILL.md",
                (
                    "---\n"
                    "name: beta\n"
                    "description: Explicit workflow.\n"
                    "disable-model-invocation: true # keep explicit\n"
                    "---\n"
                    "# Beta\n\n"
                    "Read [shared](../alpha/references/shared.md).\n"
                ),
            )
            write_text(
                plugin / "skills/beta/agents/openai.yaml",
                "policy: {allow_implicit_invocation: false, invocation_posture: explicit_only, side_effects: [external_write]}\n",
            )

            proc = run_inv(str(plugin), "--repo-root", str(root), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)

            self.assertEqual(report["skill_count"], 2)
            by_name = {s["name"]: s for s in report["skills"]}

            # Folded description counted accurately (not 2 bytes for ">-")
            self.assertGreater(by_name["alpha"]["estimated_claude_metadata_bytes"], 40)
            self.assertEqual(by_name["beta"]["claude_model_invocable"], False)
            self.assertEqual(by_name["beta"]["codex_model_invocable"], False)
            self.assertEqual(by_name["beta"]["always_loaded_metadata_bytes"], 0)
            self.assertEqual(by_name["beta"]["side_effects"], ["external_write"])

            # Complete file accounting: singular reference/ dir, root generate.sh, plugin-level script
            alpha_refs = {r["relpath"] for r in by_name["alpha"]["references"]}
            self.assertIn("skills/alpha/reference/extra.md", alpha_refs)
            alpha_scripts = {s["relpath"]: s for s in by_name["alpha"]["scripts"]}
            self.assertIn("skills/alpha/generate.sh", alpha_scripts)
            self.assertIn(
                "scripts/resolve-skill-root.sh",
                {f["relpath"] for f in report["plugin_shared_files"]},
            )
            # generate.sh is owned by alpha, so it must NOT appear as cross-skill shared consumer
            deps = report["dependency_graph"]
            self.assertEqual(deps["shared_consumers"]["scripts/resolve-skill-root.sh"], ["alpha"])
            self.assertEqual(deps["shared_consumers"]["scripts/tool.sh"], ["alpha"])
            self.assertEqual(deps["broken_links"], [])
            self.assertIn("estimate", report["load_tier_notes"])
            self.assertIn("partial", report["static_scan_notes"])
            self.assertNotIn("skills/alpha/generate.sh", deps["shared_consumers"])
            self.assertEqual(
                deps["shared_consumers"]["skills/alpha/references/shared.md"],
                ["alpha", "beta"],
            )
            # Load directive + sibling import matched; only orphan.md stays unmatched
            self.assertNotIn("skills/alpha/reference/extra.md", deps["unreferenced_by_static_scan"])
            self.assertNotIn("skills/alpha/scripts/helper_mod.py", deps["unreferenced_by_static_scan"])
            self.assertIn("skills/alpha/references/orphan.md", deps["unreferenced_by_static_scan"])

            # Bare `def describe_schema()` AND prose mentioning "in this case --describe-schema" must be False
            self.assertFalse(alpha_scripts["skills/alpha/scripts/check_alpha.py"]["has_describe_schema"])
            write_text(
                plugin / "skills/alpha/scripts/prose_only.py",
                '#!/usr/bin/env python3\n"""In this case --describe-schema is unsupported."""\n',
            )

            # Adding CLI-wired --describe-schema reports True
            write_text(
                plugin / "skills/alpha/scripts/alpha_ops.py",
                (
                    "#!/usr/bin/env python3\n"
                    "import argparse\n"
                    "p = argparse.ArgumentParser()\n"
                    "p.add_argument('--describe-schema', action='store_true')\n"
                    "def write_alpha(p, s): p.write_text(s)\n"
                ),
            )
            proc2 = run_inv(str(plugin), "--repo-root", str(root), "--json")
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            rwp2 = json.loads(proc2.stdout)["read_write_parity"]
            ops_entry = [s for s in rwp2["scripts_inventory"] if s["relpath"].endswith("alpha_ops.py")][0]
            prose_entry = [s for s in rwp2["scripts_inventory"] if s["relpath"].endswith("prose_only.py")][0]
            self.assertTrue(ops_entry["has_describe_schema"])
            self.assertFalse(prose_entry["has_describe_schema"])
            self.assertEqual(rwp2["validator_without_writer_candidates"], [])

    def test_flat_layout_unreadable_policy_own_adapter_link_and_missing_exec_directive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Flat plugin where repo_root == plugin_root: AGENTS.md must NOT be double-counted
            # and private v1-_draft/ must be excluded from plugin_shared_files
            write_text(root / "AGENTS.md", "# Root rules\n")
            write_text(root / "scripts/shared_helper.sh", "#!/usr/bin/env bash\necho hi\n")
            write_text(root / "v1-_draft/SKILL.md", "---\nname: v1-_draft\ndescription: Private.\n---\n")
            write_text(
                root / "gamma/SKILL.md",
                (
                    "---\nname: gamma\ndescription: Gamma skill.\ndisable-model-invocation: true\n---\n"
                    "# Gamma\n\nInspect [adapter](agents/openai.yaml), run `scripts/missing.py`, "
                    "and run `scripts/render.py` to create `assets/output.png`.\n"
                ),
            )
            write_text(root / "gamma/scripts/render.py", "#!/usr/bin/env python3\nprint('ok')\n")
            # List-valued policy -> policy_status unreadable, codex_model_invocable None, model_invocable None (not False!)
            write_text(
                root / "gamma/agents/openai.yaml",
                'interface:\n  display_name: "Gamma"\npolicy:\n  - false\n',
            )
            proc = run_inv(str(root), "--repo-root", str(root), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)

            # Flat plugin includes scripts/shared_helper.sh, excludes AGENTS.md and v1-_draft/
            shared_rels = {f["relpath"] for f in report["plugin_shared_files"]}
            self.assertIn("scripts/shared_helper.sh", shared_rels)
            self.assertNotIn("AGENTS.md", shared_rels)
            self.assertFalse(any("v1-_draft" in rel for rel in shared_rels))

            # Skill linking to its own agents/openai.yaml is NOT a cross-skill shared consumer
            self.assertNotIn("gamma/agents/openai.yaml", report["dependency_graph"]["shared_consumers"])

            # Explicit `run scripts/missing.py` produces broken_links, while generated output `assets/output.png` does NOT
            broken_targets = [b["target"] for b in report["dependency_graph"]["broken_links"]]
            self.assertIn("scripts/missing.py", broken_targets)
            self.assertNotIn("assets/output.png", broken_targets)

            # List-valued adapter policy with Claude disabled surfaces as unknown (None), never False
            gamma = report["skills"][0]
            self.assertEqual(gamma["policy_status"], "unreadable")
            self.assertFalse(gamma["claude_model_invocable"])
            self.assertIsNone(gamma["codex_model_invocable"])
            self.assertIsNone(gamma["model_invocable"])
            self.assertIsNone(gamma["side_effects"])

    def test_ancestor_escaping_symlinks_are_never_traversed_or_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            plugin = base / "plugin"
            plugin.mkdir()
            outside = base / "outside"
            write_text(
                outside / "skills/secret-skill/SKILL.md",
                "---\nname: secret-skill\ndescription: Outside skill.\n---\n# Secret\n",
            )
            write_text(outside / "manifest/plugin.json", '{"name":"outside"}\n')
            write_text(outside / "agents/openai.yaml", "policy:\n  invocation_posture: implicit\n")

            # Escape via skills/ dir symlink AND .claude-plugin dir symlink
            (plugin / "skills").symlink_to(outside / "skills")
            (plugin / ".claude-plugin").symlink_to(outside / "manifest")

            proc = run_inv(str(plugin), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["skill_count"], 0)
            self.assertEqual(report["always_loaded_files"], [])
            self.assertTrue(any(s["path"] == "skills" for s in report["escaping_symlinks"]))

            # Also test escaping agents/ directory symlink inside a real skill
            plugin2 = base / "plugin2"
            write_text(
                plugin2 / "skills/real-skill/SKILL.md",
                "---\nname: real-skill\ndescription: Real.\n---\n# Real\n",
            )
            (plugin2 / "skills/real-skill/agents").symlink_to(outside / "agents")
            proc2 = run_inv(str(plugin2), "--json")
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            rep2 = json.loads(proc2.stdout)
            self.assertEqual(rep2["skills"][0]["invocation_posture"], None)
            self.assertTrue(any(s["path"] == "skills/real-skill/agents" for s in rep2["escaping_symlinks"]))

    def test_missing_root_and_invalid_cli_flags_emit_structured_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = run_inv_subprocess(str(Path(tmp) / "does-not-exist"), "--json")
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(json.loads(missing.stderr)["error"]["code"], "path_not_found")

            bad_flag = run_inv_subprocess("--unknown-flag")
            self.assertEqual(bad_flag.returncode, 2)
            self.assertEqual(json.loads(bad_flag.stderr)["error"]["code"], "invalid_argument")

    def test_live_v1tamins_plugin_inventory(self) -> None:
        proc = run_inv(str(PLUGIN_ROOT), "--repo-root", str(REPO_ROOT), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertGreater(report["skill_count"], 10)
        self.assertEqual(report["escaping_symlinks"], [])
        self.assertEqual(report["dependency_graph"]["broken_links"], [])
        self.assertIn("scripts/resolve-skill-root.sh", {f["relpath"] for f in report["plugin_shared_files"]})
        resolver = "scripts/resolve-skill-root.sh"
        callers = sorted(
            entry.parent.name for entry in (PLUGIN_ROOT / "skills").glob("v1-*/SKILL.md")
            if not entry.parent.name.startswith("v1-_") and resolver in entry.read_text()
        )
        self.assertEqual(report["dependency_graph"]["shared_consumers"][resolver], callers)
        self.assertNotIn(
            "v1-skilling-it",
            report["read_write_parity"]["validator_without_writer_candidates"],
        )


if __name__ == "__main__":
    unittest.main()
