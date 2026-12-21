"""The selected resolver owns helper lookup, even inside another checkout."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class TestSkillRoot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.checkout = self.home / "checkout"
        self.installed = self.home / "installed package"
        self.local = self.checkout / "plugins/v1tamins"
        self.relative = Path("skills/v1-example")
        self.marker = "scripts/example.py"
        resolver = Path(__file__).resolve().parents[1] / "plugins/v1tamins/scripts/resolve-skill-root.sh"
        for root in [self.installed, self.local]:
            (root / "scripts").mkdir(parents=True)
            shutil.copy2(resolver, root / "scripts")
            skill = root / self.relative
            (skill / "scripts").mkdir(parents=True)
            (skill / "SKILL.md").write_text(root.name)
            (skill / self.marker).write_text(root.name)

    def resolve(self, root, *args, cwd=None):
        return subprocess.run(
            [root / "scripts/resolve-skill-root.sh", *args],
            cwd=cwd or self.checkout, capture_output=True, text=True,
            env={"HOME": str(self.home), "PATH": os.defpath,
                 "CLAUDE_PLUGIN_ROOT": str(self.installed)},
        )

    def test_selection_is_independent_of_checkout_and_environment(self):
        for root in [self.installed, self.local]:
            for cwd in [self.home, self.checkout]:
                result = self.resolve(root, "v1-example", self.marker, cwd=cwd)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), str(root / self.relative))

    def test_missing_resource_does_not_fall_back(self):
        for name in [self.marker, "SKILL.md"]:
            resource = self.installed / self.relative / name
            resource.unlink()
            result = self.resolve(self.installed, "v1-example", self.marker)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            resource.write_text("restored")

    def test_imported_parser_must_belong_to_the_package(self):
        skills = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills"
        outside = self.home / "outside.py"
        outside.write_text("raise SystemExit(77)")
        parser = self.installed / "skills/v1-skilling-it/scripts/lint_skill.py"
        parser.parent.mkdir(parents=True)
        parser.symlink_to(outside)
        for helper, arg in [("v1-skilling-it/scripts/skill_ops.py", "--describe-schema"),
                            ("v1-bigxtha-plugin/scripts/plugin_inventory.py", str(self.local))]:
            script = self.installed / "skills" / helper
            script.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skills / helper, script)
            result = subprocess.run([sys.executable, script, arg], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(json.loads(result.stderr)["error"]["code"], "invalid_dependency")

    def test_review_operations_reject_missing_or_linked_ledger(self):
        source = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills/v1-address-review/scripts"
        script = self.installed / "scripts/pr-review-ops.py"
        shutil.copy2(source / script.name, script)
        ledger = script.with_name("fetch-review-ledger.py")
        for linked in (False, True):
            if linked:
                ledger.symlink_to(source / ledger.name)
            result = subprocess.run([sys.executable, script, "describe-schema"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stderr)["code"], "invalid_dependency")

    def test_linked_scripts_directory_with_logical_paths(self):
        scripts = self.installed / "scripts"
        scripts.rename(self.installed / "saved")
        scripts.symlink_to(self.local / "scripts")
        for name in ("$PWD/resolve-skill-root.sh", "$PWD/./resolve-skill-root.sh",
                     "resolve-skill-root.sh", "./resolve-skill-root.sh"):
            result = subprocess.run(
                ["/bin/bash", "-c", 'cd "$1" && /bin/bash "' + name + '" v1-example scripts/example.py',
                 "test", scripts], capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stdout, "")

    def test_broken_siblings_return_structured_errors(self):
        skills = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills"
        for helper, arg, status in [
            ("v1-skilling-it/scripts/skill_ops.py", "--describe-schema", 2),
            ("v1-bigxtha-plugin/scripts/plugin_inventory.py", str(self.local), 2),
            ("v1-address-review/scripts/pr-review-ops.py", "describe-schema", 1),
        ]:
            script = self.installed / "skills" / helper
            script.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skills / helper, script)
            sibling = (script.with_name("fetch-review-ledger.py") if status == 1 else
                       self.installed / "skills/v1-skilling-it/scripts/lint_skill.py")
            sibling.parent.mkdir(parents=True, exist_ok=True)
            for content in ("", "def broken(", "raise SystemExit(77)"):
                with self.subTest(helper=helper, content=content):
                    sibling.write_text(content)
                    result = subprocess.run([sys.executable, script, arg], capture_output=True, text=True)
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertEqual(result.stdout, "")
                    payload = json.loads(result.stderr)
                    self.assertEqual((payload if status == 1 else payload["error"])["code"], "invalid_dependency")

    def test_unsafe_arguments_and_links(self):
        for args in [(), ("../skills/v1-example", self.marker),
                     ("v1-example", "../v1-example/SKILL.md"), ("v1-example", "/SKILL.md")]:
            result = self.resolve(self.installed, *args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
        for relative in [self.marker, "scripts", "SKILL.md", "."]:
            target = self.installed / self.relative / relative
            saved = target.with_name(target.name + ".saved")
            target.rename(saved)
            target.symlink_to(self.local / self.relative / relative)
            result = self.resolve(self.installed, "v1-example", self.marker)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            target.unlink()
            saved.rename(target)


if __name__ == "__main__":
    unittest.main()
