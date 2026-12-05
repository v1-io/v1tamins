#!/usr/bin/env python3
"""Offline unit tests for plugins/v1tamins/skills/v1-bigxtha-plugin/scripts/plugin_inventory.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-bigxtha-plugin/scripts/plugin_inventory.py"
PLUGIN_ROOT = REPO_ROOT / "plugins/v1tamins"


def run_inv(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestPluginInventory(unittest.TestCase):
    def test_describe_schema(self) -> None:
        proc = run_inv("--describe-schema")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        schema = json.loads(proc.stdout)
        self.assertEqual(schema["tool"], "plugin_inventory")
        self.assertTrue(schema["read_only"])
        self.assertFalse(schema["executes_inspected_scripts"])
        self.assertIn("load_tier_totals", schema["output_sections"])
        self.assertIn("read_write_parity", schema["output_sections"])

    def test_load_tiers_shared_consumers_and_validator_without_writer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "plugins/sample"
            write_text(root / "AGENTS.md", "# Repo Rules\nKeep it small.\n")
            write_text(plugin / ".claude-plugin/plugin.json", '{"name": "sample"}\n')

            # Skill A: model-invocable, ships a validator WITHOUT a writer, owns shared ref
            write_text(
                plugin / "skills/alpha/SKILL.md",
                (
                    "---\nname: alpha\ndescription: Validates alpha artifacts.\n---\n"
                    "# Alpha\n\nRead [shared.md](references/shared.md) and run [check_alpha.py](scripts/check_alpha.py).\n"
                ),
            )
            write_text(plugin / "skills/alpha/references/shared.md", "# Shared\n\nContract.\n")
            write_text(plugin / "skills/alpha/references/orphan.md", "# Orphan\n\nUnused.\n")
            write_text(
                plugin / "skills/alpha/scripts/check_alpha.py",
                '#!/usr/bin/env python3\ndef validate_alpha():\n    return "validation_error"\n',
            )

            # Skill B: explicit-only (disable-model-invocation: true -> 0 always-loaded metadata bytes),
            # consumes Alpha's shared reference
            write_text(
                plugin / "skills/beta/SKILL.md",
                (
                    "---\nname: beta\ndescription: Explicit workflow.\ndisable-model-invocation: true\n---\n"
                    "# Beta\n\nRead [shared](../alpha/references/shared.md).\n"
                ),
            )
            write_text(
                plugin / "skills/beta/agents/openai.yaml",
                "policy:\n  allow_implicit_invocation: false\n  invocation_posture: explicit_only\n  side_effects:\n    - external_write\n",
            )

            proc = run_inv(str(plugin), "--repo-root", str(root), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)

            self.assertEqual(report["skill_count"], 2)
            totals = report["load_tier_totals"]
            self.assertGreater(totals["always_loaded_repo_bytes"], 0)
            self.assertGreater(totals["always_loaded_manifest_bytes"], 0)
            # Only alpha contributes to always_loaded_skill_metadata_bytes (beta is disable-model-invocation)
            by_name = {s["name"]: s for s in report["skills"]}
            self.assertGreater(by_name["alpha"]["always_loaded_metadata_bytes"], 0)
            self.assertEqual(by_name["beta"]["always_loaded_metadata_bytes"], 0)
            self.assertEqual(by_name["beta"]["invocation_posture"], "explicit_only")
            self.assertEqual(by_name["beta"]["side_effects"], ["external_write"])

            # Shared consumer map and orphan detection
            deps = report["dependency_graph"]
            self.assertEqual(
                deps["shared_consumers"]["skills/alpha/references/shared.md"],
                ["alpha", "beta"],
            )
            self.assertIn("skills/alpha/references/orphan.md", deps["unreferenced_files"])
            self.assertEqual(deps["broken_links"], [])

            # Read-write parity flags alpha as validator-without-writer candidate
            rwp = report["read_write_parity"]
            self.assertEqual(rwp["validator_without_writer_candidates"], ["alpha"])
            self.assertIn("skills/alpha/scripts/check_alpha.py", rwp["scripts_missing_describe_schema"])

            # Adding a sibling mutator with --describe-schema clears alpha from candidates
            write_text(
                plugin / "skills/alpha/scripts/alpha_ops.py",
                (
                    "#!/usr/bin/env python3\n"
                    'def describe_schema(): return {}\n'
                    'def write_alpha(p, s): p.write_text(s)\n'
                ),
            )
            proc2 = run_inv(str(plugin), "--repo-root", str(root), "--json")
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            rwp2 = json.loads(proc2.stdout)["read_write_parity"]
            self.assertEqual(rwp2["validator_without_writer_candidates"], [])
            self.assertNotIn("skills/alpha/scripts/alpha_ops.py", rwp2["scripts_missing_describe_schema"])

    def test_escaping_symlink_and_missing_root_handled_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            plugin = base / "plugin"
            outside = base / "secret.txt"
            outside.write_text("top secret", encoding="utf-8")
            write_text(
                plugin / "skills/gamma/SKILL.md",
                "---\nname: gamma\ndescription: Gamma skill.\n---\n# Gamma\n\nSee [leak](references/leak.md).\n",
            )
            (plugin / "skills/gamma/references").mkdir(parents=True)
            (plugin / "skills/gamma/references/leak.md").symlink_to(outside)

            proc = run_inv(str(plugin), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(len(report["escaping_symlinks"]), 1)
            self.assertEqual(report["dependency_graph"]["broken_links"][0]["reason"], "symlink_escapes_plugin_root")

            missing = run_inv(str(base / "does-not-exist"), "--json")
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(json.loads(missing.stderr)["error"]["code"], "path_not_found")

    def test_live_v1tamins_plugin_inventory(self) -> None:
        proc = run_inv(str(PLUGIN_ROOT), "--repo-root", str(REPO_ROOT), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertGreater(report["skill_count"], 10)
        self.assertEqual(report["escaping_symlinks"], [])
        self.assertEqual(report["dependency_graph"]["broken_links"], [])
        # v1-skilling-it ships both lint_skill.py and skill_ops.py, so it must NOT appear as validator-without-writer
        self.assertNotIn(
            "v1-skilling-it",
            report["read_write_parity"]["validator_without_writer_candidates"],
        )


if __name__ == "__main__":
    unittest.main()
