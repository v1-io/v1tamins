#!/usr/bin/env python3
"""Check that the v1tamins plugin package is consistent.

The shipped skill linter owns frontmatter, Codex metadata, posture and Markdown
link checks. This script runs it on every skill, then adds the rules that only
make sense for this repository: manifests, versions, README coverage, declared
side effects, helper paths, skill names and public portability.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "plugins/v1tamins/skills/v1-skilling-it/scripts"))
sys.dont_write_bytecode = True
from lint_skill import FENCE_RE, YamlParseError, lint_skill, parse_yaml  # noqa: E402

SIDE_EFFECTS = {"browser_capture", "external_write", "git_remote", "peer_launch"}
# v1-io is the GitHub organization, not a skill.
SKILL_NAME = re.compile(r"(?<![\w.-])v1-(?!io(?![\w-]))[a-z0-9]+(?:-[a-z0-9]+)*")
CATALOG_ROW = re.compile(r"^\| \[`/(v1-[a-z0-9-]+)`\]\((.*?)\) \| (\*\*Explicit\.\*\*)?", re.M)
FENCED_SHELL = re.compile(r"```(?:bash|sh)\n(.*?)\n\s*```", re.S)
MUTATION = re.compile(r"(?:^|\s)(?:gh pr (?:edit|create|comment|merge|review)|git push)\b")
GH_API = re.compile(r"(?:^|\s)gh api\s")
GH_API_GET = re.compile(r"\s(?:-X|--method)[\s=]+GET\b", re.I)
GH_API_WRITE = re.compile(
    r"\s(?:-X|--method)[\s=]+(?:POST|PATCH|PUT|DELETE)\b|\s(?:-f|-F|--field|--raw-field|--input)[\s=]", re.I
)
HELPER_VERB = re.compile(r"\b(?:read|run|use|follow|following|helper|starting point)\b", re.I)
HELPER_PATH = re.compile(r"`((?:references?|scripts)/[^`\s]+)`")
ROOT_PATH = re.compile(r"\$\{?SKILL_(?:ROOT|DIR)\}?/((?:references?|scripts)/[A-Za-z0-9._/-]+)")
INVOKE_VERB = re.compile(r"\b(?:invoke|recommend|recommended|fall back|fallback|chains? to|run|use|using)\b", re.I)
NONPORTABLE = {
    "resolve helpers from the skill directory, not the repository root": re.compile(
        r"^\s*plugins/v1tamins/skills/v1-[^\s`]+/[^\s`]+\.(?:sh|py)(?:\s|$)"),
    "don't hardcode a host's plugin cache or private notes folder": re.compile(
        r"(?:\$HOME|~)/\.claude/plugins/(?:marketplaces|cache)/|\.claude/session-notes"),
}


def is_mutation(line: str) -> bool:
    line = line.strip()
    if line.startswith("#"):
        return False
    if MUTATION.search(line):
        return True
    if not GH_API.search(line):
        return False
    if re.search(r"gh api graphql\b", line):
        return bool(re.search(r"\bmutation\b", line))
    return not GH_API_GET.search(line) and bool(GH_API_WRITE.search(line))


def skill_dirs(skills: Path) -> list[Path]:
    return sorted(p for p in skills.iterdir() if p.is_dir() and not p.name.startswith((".", "v1-_")))


def check_manifests(repo: Path) -> list[str]:
    paths = {
        "package": "package.json",
        "codex": "plugins/v1tamins/.codex-plugin/plugin.json",
        "claude": "plugins/v1tamins/.claude-plugin/plugin.json",
        "codex_market": ".agents/plugins/marketplace.json",
        "claude_market": ".claude-plugin/marketplace.json",
    }
    data, errors = {}, []
    for key, path in paths.items():
        try:
            data[key] = json.loads((repo / path).read_text())
        except (OSError, ValueError) as error:
            errors.append(f"{path}: {error}")
    if errors:
        return errors
    if data["codex"].get("skills") != "./skills/":
        errors.append(f"{paths['codex']}: skills must be ./skills/")
    sources = {
        "codex_market": lambda plugin: plugin.get("source", {}).get("path"),
        "claude_market": lambda plugin: plugin.get("source"),
    }
    for key, source in sources.items():
        if not any(p.get("name") == "v1tamins" and source(p) == "./plugins/v1tamins" for p in data[key]["plugins"]):
            errors.append(f"{paths[key]}: must expose v1tamins from ./plugins/v1tamins")
    versions = {key: data[key].get("version") for key in ("package", "codex", "claude")}
    if len(set(versions.values())) != 1:
        errors.append(f"version drift: {versions} (run scripts/sync-plugin-versions.sh)")
    return errors


def check_skill(skill: Path, names: set[str], bare_names: re.Pattern[str]) -> tuple[list[str], bool]:
    """Return this skill's errors and whether it must be invoked explicitly."""
    errors = [
        f"{f['path']}:{f.get('line') or 1}: {f['message']}"
        for f in lint_skill(skill, "all")["findings"]
        if f["severity"] == "error"
    ]
    if not skill.name.startswith("v1-"):
        errors.append("directory must use the v1- prefix")
    try:
        text = (skill / "SKILL.md").read_text()
        front = parse_yaml(text.split("---\n", 2)[1])[0]
        policy = parse_yaml((skill / "agents/openai.yaml").read_text())[0]["policy"]
        effects = set(policy.get("side_effects") or [])
        posture = policy["invocation_posture"]
    except (OSError, IndexError, KeyError, TypeError, ValueError, YamlParseError) as error:
        return errors + [f"SKILL.md and agents/openai.yaml need valid metadata with policy.invocation_posture ({error!r})"], False

    if effects - SIDE_EFFECTS:
        errors.append(f"unknown side_effects: {sorted(effects - SIDE_EFFECTS)}")
    if effects and posture == "implicit":
        errors.append("skills with side_effects must be selective_implicit or explicit_only")
    if not effects and any(is_mutation(line) for block in FENCED_SHELL.findall(text) for line in block.splitlines()):
        errors.append("SKILL.md runs mutation commands but policy.side_effects is empty")

    package = skill.parent.parent.resolve()
    for path in sorted(p for p in skill.rglob("*") if p.suffix in {".md", ".yaml", ".yml", ".sh", ".py"}):
        fence = ""
        for number, line in enumerate(path.read_text().splitlines(), 1):
            where = f"{path.relative_to(skill)}:{number}"
            errors += [f"{where}: {message}" for message, pattern in NONPORTABLE.items() if pattern.search(line)]
            if path.suffix == ".md":
                if marker := FENCE_RE.match(line):
                    if not fence:
                        fence = marker[1]
                    elif marker[1].startswith(fence):
                        fence = ""
                helpers = ROOT_PATH.findall(line)
                if not fence and HELPER_VERB.search(line):
                    helpers += HELPER_PATH.findall(line)
                for helper in helpers:
                    target = (skill / helper).resolve()
                    if not target.exists() or not target.is_relative_to(package):
                        errors.append(f"{where}: missing bundled file {helper}")
            if path.suffix in {".md", ".yaml"}:
                for match in bare_names.finditer(line):
                    if match["command"] or INVOKE_VERB.search(line):
                        errors.append(f"{where}: add the v1- prefix to {match[0]}")
                errors += [f"{where}: {n} is not a distributed skill" for n in SKILL_NAME.findall(line) if n not in names]
    return errors, front.get("disable-model-invocation") is True


def check_catalog(repo: Path, explicit: dict[str, bool]) -> list[str]:
    """Check that the README tables, the only list of skills, match the package."""
    text, errors = {}, []
    for path in ("README.md", "AGENTS.md", "plugins/v1tamins/.codex-plugin/plugin.json"):
        try:
            text[path] = (repo / path).read_text()
        except OSError as error:
            return errors + [f"{path}: {error}"]
        unknown = set(SKILL_NAME.findall(text[path])) - set(explicit)
        errors += [f"{path}: {name} is not a distributed skill" for name in sorted(unknown)]
    rows = CATALOG_ROW.findall(text["README.md"])
    for name, only_explicit in explicit.items():
        found = [(link, bool(marker)) for listed, link, marker in rows if listed == name]
        if [link for link, _ in found] != [f"plugins/v1tamins/skills/{name}/SKILL.md"]:
            errors.append(f"README.md: needs exactly one table row for {name}, linked to its SKILL.md")
        elif found[0][1] != only_explicit:
            errors.append(f"README.md: the **Explicit.** marker for {name} does not match its metadata")
    return errors


def validate(repo: Path, verbose: bool = False) -> list[str]:
    errors = check_manifests(repo)
    skills = repo / "plugins/v1tamins/skills"
    found = skill_dirs(skills)
    if not found:
        return errors + ["no plugin skills found"]
    names = "|".join(sorted((re.escape(s.name.removeprefix("v1-")) for s in found), key=len, reverse=True))
    # Matches /debug, $debug and `debug`, but not /v1-debug or a path segment.
    bare_names = re.compile(rf"(?<![\w/-])(?P<command>[/$])(?:{names})(?![\w/-])|`(?:{names})`")
    explicit = {}
    for skill in found:
        problems, explicit[skill.name] = check_skill(skill, {s.name for s in found}, bare_names)
        errors += [f"{skill.name}/{problem}" for problem in problems]
        if verbose and not problems:
            print(f"ok: {skill.name}")
    return errors + check_catalog(repo, explicit)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verbose", action="store_true", help="print each skill that passes")
    args = parser.parse_args()
    errors = validate(REPO, args.verbose)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    portability = subprocess.run([sys.executable, str(REPO / "scripts/check-shared-portability.py"), str(REPO)])
    if errors or portability.returncode:
        return 1
    print("Plugin validation checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
