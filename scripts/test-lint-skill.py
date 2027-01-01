#!/usr/bin/env python3
"""Offline unit tests for plugins/v1tamins/skills/v1-skilling-it/scripts/lint_skill.py."""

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
SCRIPT = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it/scripts/lint_skill.py"
SKILLING_IT_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-skilling-it"
BIGXTHA_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-bigxtha-plugin"
LAND_PR_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-land-pr"
ADDRESS_REVIEW_DIR = REPO_ROOT / "plugins/v1tamins/skills/v1-address-review"

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("lint_skill", SCRIPT)
lint_skill_mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(lint_skill_mod)


def run_cli_subprocess(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            rc = int(lint_skill_mod.main(list(args)))
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return subprocess.CompletedProcess(
        [sys.executable, str(SCRIPT), *args], rc, stdout.getvalue(), stderr.getvalue()
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def create_valid_skill(
    root: Path,
    name: str = "sample-skill",
    *,
    extra_fm: str = "",
    body: str = "# Sample Skill\n\nRead [guide.md](references/guide.md) when needed.\n",
    openai_yaml: str | None = None,
    include_ref: bool = True,
) -> Path:
    skill_dir = root / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    fm_lines = [
        "---",
        f"name: {name}",
        "description: Validates sample inputs cleanly. Use when checking sample skill behavior.",
    ]
    if extra_fm:
        fm_lines.append(extra_fm.rstrip("\n"))
    fm_lines.append("---")
    write_text(skill_dir / "SKILL.md", "\n".join(fm_lines) + "\n" + body)
    if include_ref:
        write_text(skill_dir / "references/guide.md", "# Guide\n\nFocused guidance.\n")
    if openai_yaml is not None:
        write_text(skill_dir / "agents/openai.yaml", openai_yaml)
    return skill_dir


DEFAULT_OPENAI_YAML = """\
interface:
  display_name: "Sample Skill"
  short_description: "Validate sample inputs cleanly"
  default_prompt: "Use $sample-skill to validate sample inputs."

policy:
  allow_implicit_invocation: true
  invocation_posture: implicit
  side_effects: []
"""


class DescribeSchemaTests(unittest.TestCase):
    def test_describe_schema_matches_live_constants_all_scopes(self) -> None:
        for scope in ("portable", "anthropic", "openai", "all"):
            res = run_cli("--describe-schema", scope)
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload, lint_skill_mod.describe_schema(scope))
            self.assertEqual(payload["scope"], scope)
            self.assertEqual(payload["valid_hosts"], list(lint_skill_mod.VALID_HOSTS))

            if scope in ("portable", "all"):
                portable = payload["portable"]
                self.assertEqual(portable["name"]["regex"], lint_skill_mod.NAME_REGEX_STR)
                self.assertEqual(portable["name"]["min_length"], lint_skill_mod.NAME_MIN_LENGTH)
                self.assertEqual(portable["name"]["max_length"], lint_skill_mod.NAME_MAX_LENGTH)
                self.assertEqual(
                    portable["description"]["max_length"], lint_skill_mod.DESCRIPTION_MAX_LENGTH
                )
                self.assertEqual(
                    portable["compatibility"]["max_length"], lint_skill_mod.COMPATIBILITY_MAX_LENGTH
                )
                self.assertEqual(
                    portable["frontmatter_fields"]["required"],
                    list(lint_skill_mod.PORTABLE_REQUIRED_FIELDS),
                )
                self.assertEqual(
                    portable["frontmatter_fields"]["optional"],
                    list(lint_skill_mod.PORTABLE_OPTIONAL_FIELDS),
                )

            if scope in ("anthropic", "all"):
                self.assertEqual(
                    payload["anthropic"]["frontmatter_fields"],
                    list(lint_skill_mod.ANTHROPIC_FRONTMATTER_FIELDS),
                )
                self.assertEqual(
                    payload["anthropic"]["context_values"],
                    list(lint_skill_mod.ANTHROPIC_CONTEXT_VALUES),
                )

            if scope in ("openai", "all"):
                self.assertEqual(
                    payload["openai"]["policy"]["invocation_posture_values"],
                    list(lint_skill_mod.OPENAI_INVOCATION_POSTURES),
                )
                self.assertEqual(
                    payload["openai"]["interface"]["required_non_empty_strings"],
                    list(lint_skill_mod.OPENAI_REQUIRED_INTERFACE_FIELDS),
                )
                self.assertIn("invalid_boolean_field", payload["finding_codes"])
                self.assertIn("unknown_openai_policy_field", payload["finding_codes"])

            if scope in ("portable", "all"):
                self.assertIn("missing_skill_dir_arg", payload["finding_codes"])

    def test_describe_schema_default_scope_is_all(self) -> None:
        res = run_cli_subprocess("--describe-schema")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["scope"], "all")
        self.assertIn("portable", payload)
        self.assertIn("anthropic", payload)
        self.assertIn("openai", payload)


class ValidSkillTests(unittest.TestCase):
    def test_synthetic_skill_passes_all_hosts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = create_valid_skill(
                Path(tmp),
                name="demo-skill",
                extra_fm=(
                    "license: MIT\n"
                    "compatibility: Requires python3 >= 3.10\n"
                    "metadata:\n"
                    "  owner: \"platform\"\n"
                    "  version: \"1.0\"\n"
                    "allowed-tools: Bash Read\n"
                ),
                openai_yaml=DEFAULT_OPENAI_YAML,
            )
            for host in ("portable", "anthropic", "openai", "all"):
                res = run_cli(str(skill_dir), "--host", host, "--json")
                self.assertEqual(res.returncode, 0, f"host={host} stdout={res.stdout} stderr={res.stderr}")
                report = json.loads(res.stdout)
                self.assertTrue(report["ok"])
                self.assertEqual(report["summary"]["errors"], 0)
                self.assertEqual(report["summary"]["warnings"], 0)

    def test_host_extensions_and_project_conventions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = create_valid_skill(
                Path(tmp), name="host-example", extra_fm="allowed-tools: [Read, Grep]\n",
                openai_yaml="policy:\n  products: [CODEX, CHAT]\n  allow_implicit_invocation: false\n",
            )
            for host in ("portable", "anthropic", "openai", "all"):
                res = run_cli(str(skill), "--host", host, "--json")
                self.assertEqual(res.returncode, 0, res.stdout)
                codes = {item["code"] for item in json.loads(res.stdout)["findings"]}
                self.assertNotIn("unknown_openai_policy_field", codes)
                self.assertEqual("nonportable_allowed_tools" in codes, host == "portable")
            for metadata, code in [
                ("policy:\n  invocation_posture: implicit\n", "missing_openai_interface"),
                ("interface:\n  display_name: false\n", "invalid_openai_interface_field_type"),
            ]:
                write_text(skill / "agents/openai.yaml", metadata)
                res = run_cli(str(skill), "--host", "openai", "--json")
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn(code, {f["code"] for f in json.loads(res.stdout)["findings"]})

    def test_real_v1tamins_skills_pass_host_all_and_openai(self) -> None:
        for real_dir in (SKILLING_IT_DIR, BIGXTHA_DIR, LAND_PR_DIR, ADDRESS_REVIEW_DIR):
            for host in ("all", "openai"):
                with self.subTest(skill=real_dir.name, host=host):
                    res = run_cli(str(real_dir), "--host", host, "--json")
                    self.assertEqual(res.returncode, 0, f"{real_dir} ({host}): {res.stdout}\n{res.stderr}")
                    report = json.loads(res.stdout)
                    self.assertTrue(report["ok"], f"{real_dir} ({host}): {report}")
                    self.assertEqual(report["summary"]["errors"], 0)
                    self.assertEqual(report["summary"]["warnings"], 0, f"Unexpected warnings: {report['findings']}")

    def test_yaml_apostrophes_next_line_multiline_and_block_indent(self) -> None:
        # 1. Multiline plain scalar continuation with apostrophe
        parsed, _ = lint_skill_mod.parse_yaml(
            "name: apostrophe-skill\n"
            "description: Validates a skill\n"
            "  plugin's structure. # trailing comment\n"
            "allowed-tools:\n"
            "  - user's files\n"
            "  - [user's a, other's b]\n"
        )
        self.assertEqual(parsed["description"], "Validates a skill plugin's structure.")
        self.assertEqual(parsed["allowed-tools"][0], "user's files")
        self.assertEqual(parsed["allowed-tools"][1], ["user's a", "other's b"])

        # 2. Next-line unquoted scalar with apostrophe + multiple lines
        parsed2, _ = lint_skill_mod.parse_yaml(
            "name: next-line-skill\n"
            "description:\n"
            "  Checks a user's repo.\n"
            "  Handles multiline plain scalars.\n"
            "license: MIT\n"
        )
        self.assertEqual(
            parsed2["description"],
            "Checks a user's repo. Handles multiline plain scalars.",
        )
        self.assertEqual(parsed2["license"], "MIT")

        # 3. End-to-end lint on skill using next-line multiline scalar with apostrophe
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "next-line-skill"
            write_text(
                d / "SKILL.md",
                "---\n"
                "name: next-line-skill\n"
                "description:\n"
                "  Checks a user's repo.\n"
                "  Triggers on plain multiline tests.\n"
                "allowed-tools:\n"
                "  - user's files\n"
                "---\n"
                "# Next Line Skill\n",
            )
            res = run_cli(str(d), "--host", "portable", "--json")
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertEqual(json.loads(res.stdout)["summary"]["errors"], 0)

        # 4. Block scalar under-indented line must fail with YamlParseError / invalid_frontmatter_yaml
        with self.assertRaises(lint_skill_mod.YamlParseError):
            lint_skill_mod.parse_yaml(
                "name: bad-block\n"
                "description: |\n"
                "    first line\n"
                "  under-indented line\n"
            )
        with tempfile.TemporaryDirectory() as tmp:
            d_bad = Path(tmp) / "bad-block"
            write_text(
                d_bad / "SKILL.md",
                "---\n"
                "name: bad-block\n"
                "description: |\n"
                "    first line\n"
                "  under-indented line\n"
                "---\n"
                "# Bad Block\n",
            )
            res_bad = run_cli(str(d_bad), "--host", "portable", "--json")
            self.assertEqual(res_bad.returncode, 1, res_bad.stdout)
            codes = {f["code"] for f in json.loads(res_bad.stdout)["findings"]}
            self.assertIn("invalid_frontmatter_yaml", codes)

    def test_unquoted_values_that_yaml_reads_as_syntax_are_rejected(self) -> None:
        for value in ("Refine code: use when asked", "`code` first", "@name", "%tag", "*alias", "&anchor", "- item"):
            with self.subTest(value=value), self.assertRaises(lint_skill_mod.YamlParseError):
                lint_skill_mod.parse_yaml(f"description: {value}\n")
            quoted, _ = lint_skill_mod.parse_yaml(f'description: "{value}"\n')
            self.assertEqual(quoted["description"], value)
        plain, _ = lint_skill_mod.parse_yaml("url: https://example.com/a-b\n")
        self.assertEqual(plain["url"], "https://example.com/a-b")

    def test_multiline_block_scalar_and_code_fence_links_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "folded-skill"
            write_text(
                skill_dir / "SKILL.md",
                "---\n"
                "name: folded-skill\n"
                "description: >-\n"
                "  Uses a folded description block.\n"
                "  Triggers on folded YAML tests.\n"
                "---\n"
                "# Folded Skill\n\n"
                "```markdown\n"
                "Example [broken](references/not-real.md) and [bad](file:///tmp/x)\n"
                "```\n"
                "Inline `[also-ignored](references/missing.md)` stays ignored.\n",
            )
            res = run_cli(str(skill_dir), "--host", "portable", "--json")
            self.assertEqual(res.returncode, 0, res.stdout)
            report = json.loads(res.stdout)
            self.assertTrue(report["ok"])
            self.assertEqual(report["summary"]["errors"], 0)


class ErrorFindingTests(unittest.TestCase):
    def assert_valid_finding_contract(self, findings: list[dict]) -> None:
        self.assertTrue(findings, "Expected at least one finding")
        for f in findings:
            self.assertIn(f["code"], lint_skill_mod.FINDING_CODES)
            self.assertIn(f["severity"], ("error", "warning"))
            self.assertTrue(f.get("path"), f"Missing path in finding: {f}")
            self.assertTrue(f.get("message"), f"Missing message in finding: {f}")
            self.assertTrue(f.get("action"), f"Missing actionable fix in finding: {f}")

    def test_bad_names_and_dir_mismatch(self) -> None:
        cases = [
            ("Bad-Name", "Bad-Name", "invalid_name_format"),
            ("-leading", "-leading", "invalid_name_format"),
            ("trailing-", "trailing-", "invalid_name_format"),
            ("double--hyphen", "double--hyphen", "invalid_name_format"),
            ("a" * 65, "a" * 65, "invalid_name_length"),
            ("actual-dir", "different-name", "name_dir_mismatch"),
        ]
        for dir_name, fm_name, expected_code in cases:
            with self.subTest(dir_name=dir_name, fm_name=fm_name):
                with tempfile.TemporaryDirectory() as tmp:
                    skill_dir = Path(tmp) / dir_name
                    write_text(
                        skill_dir / "SKILL.md",
                        f"---\nname: {fm_name}\ndescription: Valid description.\n---\n# Body\n",
                    )
                    res = run_cli(str(skill_dir), "--host", "portable", "--json")
                    self.assertEqual(res.returncode, 1, res.stdout)
                    report = json.loads(res.stdout)
                    self.assertFalse(report["ok"])
                    self.assert_valid_finding_contract(report["findings"])
                    codes = {f["code"] for f in report["findings"]}
                    self.assertIn(expected_code, codes)

    def test_missing_and_overlong_description(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Missing description
            d1 = Path(tmp) / "no-desc"
            write_text(d1 / "SKILL.md", "---\nname: no-desc\n---\n# Body\n")
            res1 = run_cli(str(d1), "--json")
            self.assertEqual(res1.returncode, 1)
            r1 = json.loads(res1.stdout)
            self.assert_valid_finding_contract(r1["findings"])
            self.assertIn("missing_description", {f["code"] for f in r1["findings"]})

            # Overlong description (> 1024)
            d2 = Path(tmp) / "long-desc"
            write_text(
                d2 / "SKILL.md",
                f"---\nname: long-desc\ndescription: {'x' * 1025}\n---\n# Body\n",
            )
            res2 = run_cli(str(d2), "--json")
            self.assertEqual(res2.returncode, 1)
            r2 = json.loads(res2.stdout)
            self.assert_valid_finding_contract(r2["findings"])
            self.assertIn("description_too_long", {f["code"] for f in r2["findings"]})

            # Advisory description length (200 chars -> warning, exit 0)
            d3 = Path(tmp) / "advisory-desc"
            write_text(
                d3 / "SKILL.md",
                f"---\nname: advisory-desc\ndescription: {'w' * 200}\n---\n# Body\n",
            )
            res3 = run_cli(str(d3), "--json")
            self.assertEqual(res3.returncode, 0)
            r3 = json.loads(res3.stdout)
            self.assertTrue(r3["ok"])
            self.assertIn("description_advisory_length", {f["code"] for f in r3["findings"]})

    def test_overlong_compatibility_and_non_string_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = create_valid_skill(
                Path(tmp),
                name="compat-test",
                extra_fm=f"compatibility: {'c' * 501}\nmetadata:\n  count: 42\n",
                include_ref=False,
                body="# Body\n",
            )
            res = run_cli(str(skill_dir), "--json")
            self.assertEqual(res.returncode, 1)
            report = json.loads(res.stdout)
            self.assert_valid_finding_contract(report["findings"])
            codes = {f["code"] for f in report["findings"]}
            self.assertIn("compatibility_too_long", codes)
            self.assertIn("invalid_metadata_entry_type", codes)

    def test_links_broken_file_uri_traversal_symlink_and_multihop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # Broken local link -> exit 1
            d_broken = create_valid_skill(
                tmp_path,
                name="broken-link",
                body="# Broken\n\nSee [missing](references/does-not-exist.md).\n",
                include_ref=False,
            )
            res = run_cli(str(d_broken), "--json")
            self.assertEqual(res.returncode, 1)
            r = json.loads(res.stdout)
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("broken_local_link", {f["code"] for f in r["findings"]})

            # file: URI -> exit 1
            d_file = create_valid_skill(
                tmp_path,
                name="file-uri",
                body="# File URI\n\nSee [local](file:///etc/hosts).\n",
                include_ref=False,
            )
            res = run_cli(str(d_file), "--json")
            self.assertEqual(res.returncode, 1)
            r = json.loads(res.stdout)
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("file_uri_link", {f["code"] for f in r["findings"]})

            # .. traversal escaping root -> exit 2
            outside = tmp_path / "outside.md"
            write_text(outside, "# Outside\n")
            d_trav = create_valid_skill(
                tmp_path,
                name="escape-trav",
                body="# Escape\n\nSee [outside](../outside.md).\n",
                include_ref=False,
            )
            res = run_cli(str(d_trav), "--json")
            self.assertEqual(res.returncode, 2)
            r = json.loads(res.stdout)
            self.assertFalse(r["ok"])
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("link_escapes_root", {f["code"] for f in r["findings"]})

            # Escaping symlink -> exit 2
            d_sym = create_valid_skill(
                tmp_path,
                name="escape-sym",
                body="# Escape Symlink\n\nSee [sym](references/leak.md).\n",
                include_ref=False,
            )
            (d_sym / "references").mkdir(exist_ok=True)
            (d_sym / "references/leak.md").symlink_to(outside)
            res = run_cli(str(d_sym), "--json")
            self.assertEqual(res.returncode, 2)
            r = json.loads(res.stdout)
            self.assertFalse(r["ok"])
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("symlink_escapes_root", {f["code"] for f in r["findings"]})

            # Multi-hop reference chain -> warning, exit 0
            d_hop = create_valid_skill(
                tmp_path,
                name="multi-hop",
                body="# Multi Hop\n\nSee [first](references/first.md).\n",
                include_ref=False,
            )
            write_text(d_hop / "references/first.md", "# First\n\nSee [second](second.md).\n")
            write_text(d_hop / "references/second.md", "# Second\n")
            res = run_cli(str(d_hop), "--json")
            self.assertEqual(res.returncode, 0)
            r = json.loads(res.stdout)
            self.assertTrue(r["ok"])
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("multi_hop_reference_chain", {f["code"] for f in r["findings"]})

    def test_body_over_500_lines_warns_without_failing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            long_body = "# Long\n" + ("line\n" * 505)
            skill_dir = create_valid_skill(Path(tmp), name="long-body", body=long_body, include_ref=False)
            res = run_cli(str(skill_dir), "--json")
            self.assertEqual(res.returncode, 0)
            r = json.loads(res.stdout)
            self.assertTrue(r["ok"])
            self.assertIn("body_exceeds_advisory_lines", {f["code"] for f in r["findings"]})

    def test_posture_mismatch_and_bad_booleans(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # explicit_only with allow_implicit_invocation: true and missing disable-model-invocation
            d1 = create_valid_skill(
                tmp_path,
                name="posture-bad",
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Bad Posture\"\n"
                    "  short_description: \"Short\"\n"
                    "  default_prompt: \"Prompt\"\n"
                    "policy:\n"
                    "  allow_implicit_invocation: true\n"
                    "  invocation_posture: explicit_only\n"
                ),
            )
            res1 = run_cli(str(d1), "--host", "all", "--json")
            self.assertEqual(res1.returncode, 1)
            r1 = json.loads(res1.stdout)
            self.assert_valid_finding_contract(r1["findings"])
            conflicts = [f for f in r1["findings"] if f["code"] == "posture_conflict"]
            self.assertGreaterEqual(len(conflicts), 2)

            # disable-model-invocation: true vs allow_implicit_invocation: true under --host anthropic
            d2 = create_valid_skill(
                tmp_path,
                name="anthropic-conflict",
                extra_fm="disable-model-invocation: true\n",
                openai_yaml=DEFAULT_OPENAI_YAML,
            )
            res2 = run_cli(str(d2), "--host", "anthropic", "--json")
            self.assertEqual(res2.returncode, 1)
            r2 = json.loads(res2.stdout)
            self.assert_valid_finding_contract(r2["findings"])
            self.assertIn("posture_conflict", {f["code"] for f in r2["findings"]})

            # disable-model-invocation: true with allow_implicit_invocation: false (posture omitted) passes
            d3 = create_valid_skill(
                tmp_path,
                name="aligned-explicit",
                extra_fm="disable-model-invocation: true\n",
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Aligned\"\n"
                    "  short_description: \"Short\"\n"
                    "  default_prompt: \"Prompt\"\n"
                    "policy:\n"
                    "  allow_implicit_invocation: false\n"
                ),
            )
            res3 = run_cli(str(d3), "--host", "all", "--json")
            self.assertEqual(res3.returncode, 0, res3.stdout)

            # Bad boolean types & bad context
            d4 = create_valid_skill(
                tmp_path,
                name="bad-types",
                extra_fm=(
                    "disable-model-invocation: \"true\"\n"
                    "user-invocable: \"yes\"\n"
                    "context: inline\n"
                    "unknown-custom-key: foo\n"
                ),
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Bad Types\"\n"
                    "  short_description: \"\"\n"
                    "policy:\n"
                    "  allow_implicit_invocation: \"false\"\n"
                    "  invocation_posture: bogus_mode\n"
                ),
            )
            res4 = run_cli(str(d4), "--host", "all", "--json")
            self.assertEqual(res4.returncode, 1)
            r4 = json.loads(res4.stdout)
            self.assert_valid_finding_contract(r4["findings"])
            codes = {f["code"] for f in r4["findings"]}
            self.assertIn("invalid_boolean_field", codes)
            self.assertIn("invalid_context_value", codes)
            self.assertIn("unknown_frontmatter_field", codes)
            self.assertIn("invalid_openai_interface_field_type", codes)
            self.assertIn("missing_openai_interface_field", codes)
            self.assertIn("invalid_invocation_posture", codes)

    def test_openai_parity_optional_interface_and_policy_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # selective_implicit with omitted allow_implicit_invocation -> posture_conflict
            d1 = create_valid_skill(
                tmp_path,
                name="sel-omit",
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Sel Omit\"\n"
                    "  short_description: \"Short\"\n"
                    "  default_prompt: \"Prompt\"\n"
                    "policy:\n"
                    "  invocation_posture: selective_implicit\n"
                ),
            )
            r1 = json.loads(run_cli(str(d1), "--host", "openai", "--json").stdout)
            self.assertFalse(r1["ok"])
            self.assert_valid_finding_contract(r1["findings"])
            self.assertIn("posture_conflict", {f["code"] for f in r1["findings"]})

            # implicit with allow_implicit_invocation: false -> posture_conflict
            d2 = create_valid_skill(
                tmp_path,
                name="imp-false",
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Imp False\"\n"
                    "  short_description: \"Short\"\n"
                    "  default_prompt: \"Prompt\"\n"
                    "policy:\n"
                    "  allow_implicit_invocation: false\n"
                    "  invocation_posture: implicit\n"
                ),
            )
            r2 = json.loads(run_cli(str(d2), "--host", "openai", "--json").stdout)
            self.assertFalse(r2["ok"])
            self.assert_valid_finding_contract(r2["findings"])
            self.assertIn("posture_conflict", {f["code"] for f in r2["findings"]})

            # Optional interface fields invalid, side_effects invalid, unknown policy field, bad bool under --host openai
            d3 = create_valid_skill(
                tmp_path,
                name="opt-fields",
                extra_fm="disable-model-invocation: \"true\"\n",
                openai_yaml=(
                    "interface:\n"
                    "  display_name: \"Opt Fields\"\n"
                    "  short_description: \"Short\"\n"
                    "  default_prompt: \"Prompt\"\n"
                    "  brand_color: 123\n"
                    "  icon_small: \"\"\n"
                    "policy:\n"
                    "  allow_implicit_invocation: true\n"
                    "  invocation_posture: implicit\n"
                    "  side_effects: \"git_remote\"\n"
                    "  extra_key: true\n"
                ),
            )
            res3 = run_cli(str(d3), "--host", "openai", "--json")
            self.assertEqual(res3.returncode, 1)
            r3 = json.loads(res3.stdout)
            self.assert_valid_finding_contract(r3["findings"])
            codes3 = {f["code"] for f in r3["findings"]}
            self.assertIn("invalid_openai_interface_field_type", codes3)
            self.assertIn("invalid_side_effects_type", codes3)
            self.assertIn("unknown_openai_policy_field", codes3)
            self.assertIn("invalid_boolean_field", codes3)

    def test_missing_skill_md_and_missing_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp) / "empty-skill"
            empty_dir.mkdir()
            res = run_cli_subprocess(str(empty_dir), "--json")
            self.assertEqual(res.returncode, 1)
            r = json.loads(res.stdout)
            self.assertFalse(r["ok"])
            self.assert_valid_finding_contract(r["findings"])
            self.assertIn("missing_skill_md", {f["code"] for f in r["findings"]})

            missing = Path(tmp) / "does-not-exist"
            res_missing = run_cli_subprocess(str(missing), "--json")
            self.assertEqual(res_missing.returncode, 2)
            err_env = json.loads(res_missing.stderr)
            self.assertFalse(err_env["ok"])
            self.assertEqual(err_env["error"]["code"], "skill_dir_not_found")
            self.assertTrue(err_env["error"]["action"])


if __name__ == "__main__":
    unittest.main()
