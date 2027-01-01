#!/usr/bin/env python3
"""Offline tests for scripts/validate-plugin.py, using throwaway plugin packages."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("validate_plugin", Path(__file__).with_name("validate-plugin.py"))
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)

MUTATIONS = {
    "review": 'gh pr review 12 --request-changes -b "findings"',
    "embedded edit": 'cd repo && gh pr edit 12 --title "t"',
    "push": "git push origin HEAD",
    "explicit POST": "gh api repos/o/r/issues -X POST -f title=t",
    "method=DELETE": "gh api repos/o/r/labels/bug --method=DELETE",
    "body flag defaults to POST": 'gh api repos/o/r/pulls/1/comments/2/replies -f body="Fixed"',
    "GraphQL mutation": "gh api graphql -f query='mutation { resolveReviewThread { id } }'",
}
READS = {
    "api read": "gh api repos/o/r/issues/1/comments --paginate",
    "explicit GET": "gh api repos/o/r/issues -X GET -f state=open",
    "GraphQL query": "gh api graphql -f query='query { repository { id } }'",
    "view": "gh pr view 12 --comments",
    "comment": "# gh pr merge 12",
}


ROW = "| [`/v1-fixture`](plugins/v1tamins/skills/v1-fixture/SKILL.md) | You want things done. |\n"
EXPLICIT_ROW = ROW.replace("| You", "| **Explicit.** You")


class ValidatePlugin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        self.write("package.json", '{"version": "1.0.0"}')
        for host in ("codex", "claude"):
            self.write(f"plugins/v1tamins/.{host}-plugin/plugin.json", '{"version": "1.0.0", "skills": "./skills/"}')
        self.write(".agents/plugins/marketplace.json", json.dumps(
            {"plugins": [{"name": "v1tamins", "source": {"path": "./plugins/v1tamins"}}]}))
        self.write(".claude-plugin/marketplace.json", json.dumps(
            {"plugins": [{"name": "v1tamins", "source": "./plugins/v1tamins"}]}))
        self.write("README.md", ROW)
        self.write("AGENTS.md", "Install from v1-io/v1tamins. Name skills `v1-<name>`.")
        self.skill("v1-fixture", "Do things.")

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def skill(self, name, body, posture="implicit", implicit=True, disabled=False, effects=()):
        root = f"plugins/v1tamins/skills/{name}"
        flag = "disable-model-invocation: true\n" if disabled else ""
        self.write(f"{root}/SKILL.md", f"---\nname: {name}\ndescription: Use when testing.\n{flag}---\n{body}\n")
        listed = "".join(f"\n    - {effect}" for effect in effects) or " []"
        self.write(f"{root}/agents/openai.yaml", (
            f'interface:\n  display_name: "F"\n  short_description: "F"\n  default_prompt: "Use ${name}."\n'
            f"policy:\n  allow_implicit_invocation: {str(implicit).lower()}\n"
            f"  invocation_posture: {posture}\n  side_effects:{listed}\n"
        ))

    def errors(self):
        return "\n".join(validator.validate(self.repo))

    def test_valid_package_passes(self):
        self.assertEqual(self.errors(), "")

    def test_manifest_and_version_problems(self):
        self.write("package.json", '{"version": "1.1.0"}')
        self.write(".claude-plugin/marketplace.json", '{"plugins": []}')
        self.assertIn("version drift", self.errors())
        self.assertIn("must expose v1tamins", self.errors())
        self.write("package.json", "{")
        self.assertIn("package.json", self.errors())

    def test_undeclared_mutations(self):
        for label, command in {**MUTATIONS, **READS}.items():
            with self.subTest(label):
                self.skill("v1-fixture", f"```bash\n{command}\n```")
                self.assertEqual("mutation commands" in self.errors(), label in MUTATIONS)
        self.skill("v1-fixture", "Never run gh pr edit from this skill.")
        self.assertEqual(self.errors(), "")

    def test_posture_and_side_effects(self):
        cases = [
            ("explicit_only", False, True, ["peer_launch"], True),
            ("explicit_only", True, True, ["peer_launch"], False),
            ("explicit_only", False, False, [], False),
            ("selective_implicit", True, False, ["external_write"], True),
            ("selective_implicit", False, False, ["external_write"], False),
            ("implicit", True, False, ["git_remote"], False),
            ("selective_implicit", True, False, ["teleport"], False),
        ]
        for posture, implicit, disabled, effects, valid in cases:
            with self.subTest(posture=posture, implicit=implicit, disabled=disabled, effects=effects):
                self.write("README.md", EXPLICIT_ROW if disabled else ROW)
                self.skill("v1-fixture", "Do things.", posture, implicit, disabled, effects)
                self.assertEqual(self.errors() == "", valid, self.errors())

    def test_readme_lists_every_skill(self):
        broken = ROW.replace("SKILL.md", "GONE.md")
        for text in ("Try `/v1-fixture`.", broken, EXPLICIT_ROW + ROW, ROW + broken):
            with self.subTest(text):
                self.write("README.md", text)
                self.assertIn("needs exactly one table row for v1-fixture", self.errors())
        self.write("README.md", EXPLICIT_ROW)
        self.assertIn("marker for v1-fixture does not match", self.errors())
        (self.repo / "README.md").unlink()
        self.assertIn("README.md", self.errors())

    def test_names_of_skills_that_do_not_exist(self):
        manifest = "plugins/v1tamins/.codex-plugin/plugin.json"
        places = {
            "README.md": ROW + "Then `/v1-gone`.",
            "AGENTS.md": "Keep `v1-gone` and `/v1-io-gone` explicit.",
            manifest: json.dumps({"version": "1.0.0", "skills": "./skills/", "defaultPrompt": ["/v1-gone do it"]}),
            "plugins/v1tamins/skills/v1-fixture/references/more.md": "Hand off to `v1-gone`.",
        }
        for path, text in places.items():
            with self.subTest(path):
                before = (self.repo / path).read_text() if (self.repo / path).exists() else ""
                self.write(path, text)
                for name in ("v1-gone", "v1-io-gone"):
                    self.assertEqual(f"{name} is not a distributed skill" in self.errors(), name in text)
                self.write(path, before)
                self.assertEqual(self.errors(), "")

    def test_missing_or_broken_metadata(self):
        root = "plugins/v1tamins/skills/v1-fixture"
        self.write(f"{root}/agents/openai.yaml", "policy:\n  allow_implicit_invocation: true\n")
        self.assertIn("policy.invocation_posture", self.errors())
        self.write(f"{root}/agents/openai.yaml", 'policy: "unclosed\n')
        self.assertIn("v1-fixture/", self.errors())
        (self.repo / root / "agents/openai.yaml").unlink()
        self.assertIn("v1-fixture/", self.errors())

    def test_bundled_files(self):
        broken = [
            "Run `scripts/missing.py`.",
            '```bash\npython3 "$SKILL_DIR/scripts/missing.py"\n```',
            "Read [guide](references/missing.md).",
            "Read [guide](../../../../README.md).",
            "```bash\nplugins/v1tamins/skills/v1-fixture/scripts/x.py\n```",
            "Write to .claude/session-notes.",
            "Look in ~/.claude/plugins/marketplaces/some-market.",
        ]
        for body in broken:
            with self.subTest(body):
                self.skill("v1-fixture", body)
                self.assertNotEqual(self.errors(), "")
        self.write("plugins/v1tamins/skills/v1-fixture/scripts/ok.py", "")
        self.skill("v1-fixture", "Run `scripts/ok.py`. See [docs](https://example.com).")
        self.assertEqual(self.errors(), "")
        self.write("plugins/v1tamins/skills/v1-fixture/assets/notes.md", "See [guide](missing.md).")
        self.assertIn("assets/notes.md", self.errors())

    def test_unprefixed_skill_names(self):
        for body in ("Run `/fixture` next.", "Try $fixture.", "Use `fixture` here."):
            with self.subTest(body):
                self.skill("v1-fixture", body)
                self.assertIn("add the v1- prefix", self.errors())
        self.skill("v1-fixture", "Use `v1-fixture`, tests/fixture/data, v1-io/v1tamins or the `fixture-kit` package.")
        self.assertEqual(self.errors(), "")


if __name__ == "__main__":
    unittest.main()
