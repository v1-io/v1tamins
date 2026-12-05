#!/usr/bin/env python3
"""Read-only, stdlib-only Agent Skills plugin architecture inventory.

Enumerates a plugin package deterministically without executing inspected scripts:
  - Byte and line counts split by load tier (always-loaded vs. on-demand)
  - Skill catalog with invocation posture and side-effect declarations
  - Local reference/script dependency edges, cross-skill shared consumers,
    unreferenced local files, and broken or escaping links
  - Static script inspection for `--describe-schema` support and read-write
    parity (`validator_without_writer_candidates`)

Usage:
  plugin_inventory.py <plugin-root> [--repo-root <dir>] [--json]
  plugin_inventory.py --describe-schema

Exit codes:
  0  Inventory generated (or --describe-schema)
  2  CLI usage, missing/unreadable root, or escaping path error
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any


SCHEMA_VERSION = "1.0"
EXIT_OK = 0
EXIT_USAGE_OR_ROOT_ERROR = 2

ROOT_INSTRUCTION_CANDIDATES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".cursorrules",
)
MANIFEST_CANDIDATES = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    "plugin.json",
)

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
PROSE_RESOURCE_RE = re.compile(r"`((?:references?|scripts|assets)/[^`\s]+)`")
PROSE_RESOURCE_ACTION_RE = re.compile(r"\b(read|run|use|follow|following|helper|starting point)\b", re.I)
SKILL_VAR_RESOURCE_RE = re.compile(r"\$\{?SKILL_(?:ROOT|DIR)\}?/((?:references?|scripts|assets)/[A-Za-z0-9._/-]+)")

VALIDATOR_NAME_RE = re.compile(r"(?:^|[-_])(lint|check|validat|audit|verify)", re.I)
MUTATOR_NAME_RE = re.compile(r"(?:^|[-_])(ops|init|scaffold|render|build|write|mutat|upsert|sync|generat|convert)", re.I)
DESCRIBE_SCHEMA_RE = re.compile(r"""add_argument\(\s*["']--describe-schema["']|\bdef describe_schema\s*\(""")
VALIDATOR_CONTENT_RE = re.compile(r"\bdef (?:validate_|lint_|check_)|['\"]validation_error['\"]")
MUTATOR_CONTENT_RE = re.compile(
    r"""os\.replace\(|NamedTemporaryFile\(|\.write_text\(|\.write_bytes\(|add_argument\(\s*["']--dry-run["']|add_parser\(\s*["'](?:init|upsert|build|record|rebind|scaffold)"""
)


class InventoryError(Exception):
    """Structured fail-closed error for plugin inventory."""

    def __init__(self, code: str, path: str, message: str, action: str) -> None:
        super().__init__(message)
        self.code = code
        self.path = path
        self.message = message
        self.action = action

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": {
                "code": self.code,
                "path": self.path,
                "message": self.message,
                "action": self.action,
            },
        }


def describe_schema() -> dict[str, Any]:
    """Return the machine-readable schema for plugin_inventory.py."""
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "plugin_inventory",
        "read_only": True,
        "executes_inspected_scripts": False,
        "root_instruction_candidates": list(ROOT_INSTRUCTION_CANDIDATES),
        "manifest_candidates": list(MANIFEST_CANDIDATES),
        "output_sections": [
            "plugin_root",
            "repo_root",
            "load_tier_totals",
            "always_loaded_files",
            "skills",
            "dependency_graph",
            "read_write_parity",
            "escaping_symlinks",
        ],
        "read_write_parity_note": (
            "Script role signals ('validator', 'mutator', 'helper') and "
            "'validator_without_writer_candidates' are static architectural review "
            "signals derived from filenames and source text; confirm semantically "
            "before acting."
        ),
        "exit_codes": {
            "ok": EXIT_OK,
            "usage_or_root_error": EXIT_USAGE_OR_ROOT_ERROR,
        },
    }


def _is_within(child: Path, root: Path) -> bool:
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def _rel_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _strip_inline_code(line: str) -> str:
    out: list[str] = []
    idx = 0
    n = len(line)
    while idx < n:
        if line[idx] == "`":
            tick_len = 0
            while idx + tick_len < n and line[idx + tick_len] == "`":
                tick_len += 1
            closer = line.find("`" * tick_len, idx + tick_len)
            if closer != -1:
                out.append(" " * (closer + tick_len - idx))
                idx = closer + tick_len
                continue
        out.append(line[idx])
        idx += 1
    return "".join(out)


def _extract_frontmatter_fields(text: str) -> dict[str, str]:
    """Extract top-level scalar fields from YAML frontmatter without third-party deps."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if not line.strip() or line.lstrip().startswith("#") or line[0].isspace():
            continue
        if ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        fields[key.strip()] = val
    return fields


def _extract_openai_policy(openai_path: Path) -> dict[str, Any]:
    """Extract policy.invocation_posture, allow_implicit_invocation, and side_effects."""
    result: dict[str, Any] = {
        "present": False,
        "invocation_posture": None,
        "allow_implicit_invocation": None,
        "side_effects": [],
    }
    if not openai_path.is_file() or openai_path.is_symlink():
        return result
    try:
        lines = openai_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return result

    result["present"] = True
    in_policy = False
    in_side_effects = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_policy = stripped == "policy:"
            in_side_effects = False
            continue
        if not in_policy:
            continue
        if in_side_effects and stripped.startswith("- "):
            item = stripped[2:].strip().strip('"').strip("'")
            if item:
                result["side_effects"].append(item)
            continue
        in_side_effects = False
        if ":" not in stripped:
            continue
        key, raw_val = stripped.split(":", 1)
        key = key.strip()
        val = raw_val.strip().strip('"').strip("'")
        if key == "invocation_posture":
            result["invocation_posture"] = val or None
        elif key == "allow_implicit_invocation":
            if val.lower() == "true":
                result["allow_implicit_invocation"] = True
            elif val.lower() == "false":
                result["allow_implicit_invocation"] = False
        elif key == "side_effects":
            if val == "[]":
                result["side_effects"] = []
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                result["side_effects"] = [
                    x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()
                ]
            elif val == "":
                in_side_effects = True
    return result


def _scan_links_in_markdown(
    md_path: Path,
    skill_dir: Path,
    plugin_root: Path,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Return (resolved_plugin_relpaths, broken_link_records) for a markdown file."""
    try:
        text = md_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [], []

    resolved_targets: set[str] = set()
    broken: list[dict[str, Any]] = []
    fence_char: str | None = None
    fence_len = 0

    for line_no, line in enumerate(text.splitlines(), 1):
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                fence_char = None
                fence_len = 0
            continue

        candidates: list[tuple[Path, str]] = []
        if fence_char is None:
            cleaned = _strip_inline_code(line)
            for match in LINK_RE.finditer(cleaned):
                raw_target = match.group(1).strip()
                if raw_target.startswith("<") and raw_target.endswith(">"):
                    raw_target = raw_target[1:-1].strip()
                else:
                    raw_target = raw_target.split(None, 1)[0] if raw_target else ""
                target = raw_target.split("#", 1)[0]
                if not target:
                    continue
                if SCHEME_RE.match(target):
                    continue
                candidates.append((md_path.parent, target))
            if PROSE_RESOURCE_ACTION_RE.search(line):
                for match in PROSE_RESOURCE_RE.finditer(line):
                    candidates.append((skill_dir, match.group(1)))

        for match in SKILL_VAR_RESOURCE_RE.finditer(line):
            candidates.append((skill_dir, match.group(1)))

        for base_dir, rel_target in candidates:
            lexical = Path(os.path.normpath(str(base_dir / rel_target)))
            if not _is_within(lexical, plugin_root):
                broken.append({
                    "source": _rel_posix(md_path, plugin_root),
                    "line": line_no,
                    "target": rel_target,
                    "reason": "escapes_plugin_root",
                })
                continue
            if not lexical.exists():
                broken.append({
                    "source": _rel_posix(md_path, plugin_root),
                    "line": line_no,
                    "target": rel_target,
                    "reason": "missing_target",
                })
                continue
            real_target = Path(os.path.realpath(lexical))
            if not _is_within(real_target, plugin_root):
                broken.append({
                    "source": _rel_posix(md_path, plugin_root),
                    "line": line_no,
                    "target": rel_target,
                    "reason": "symlink_escapes_plugin_root",
                })
                continue
            resolved_targets.add(_rel_posix(real_target, plugin_root))

    return sorted(resolved_targets), broken


def _inspect_script_static(script_path: Path, plugin_root: Path, skill_name: str) -> dict[str, Any]:
    """Inspect a script statically (never executes it) for schema & read-write signals."""
    st = os.lstat(script_path)
    raw = script_path.read_bytes()
    try:
        text = raw.decode("utf-8")
        lines = len(text.splitlines())
    except UnicodeDecodeError:
        text = ""
        lines = 0

    name = script_path.name
    has_describe_schema = bool(DESCRIBE_SCHEMA_RE.search(text))
    roles: list[str] = []
    if VALIDATOR_NAME_RE.search(name) or VALIDATOR_CONTENT_RE.search(text):
        roles.append("validator")
    if MUTATOR_NAME_RE.search(name) or MUTATOR_CONTENT_RE.search(text):
        roles.append("mutator")
    if not roles:
        roles.append("helper")

    return {
        "skill": skill_name,
        "relpath": _rel_posix(script_path, plugin_root),
        "bytes": len(raw),
        "lines": lines,
        "executable": bool(st.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)),
        "has_describe_schema": has_describe_schema,
        "role_signals": roles,
    }


def _scan_escaping_symlinks(root: Path) -> list[dict[str, str]]:
    escaping: list[dict[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        # Skip hidden dirs and private v1-_* dirs
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and not d.startswith("v1-_") and d != "__pycache__"
        )
        for entry_name in list(dirnames) + sorted(filenames):
            entry = dp / entry_name
            if not entry.is_symlink():
                continue
            resolved = Path(os.path.realpath(entry))
            if not _is_within(resolved, root):
                escaping.append({
                    "path": _rel_posix(entry, root),
                    "target": os.readlink(entry),
                })
    return escaping


def _resolve_dir_arg(path_arg: str, label: str) -> Path:
    raw = Path(path_arg)
    if not raw.exists():
        raise InventoryError(
            "path_not_found",
            path_arg,
            f"{label} '{path_arg}' does not exist.",
            f"Pass an existing directory for {label}.",
        )
    if not raw.is_dir():
        raise InventoryError(
            "path_not_directory",
            path_arg,
            f"{label} '{path_arg}' is not a directory.",
            f"Pass a directory path for {label}.",
        )
    return Path(os.path.realpath(raw))


def build_inventory(plugin_root_arg: str, repo_root_arg: str | None = None) -> dict[str, Any]:
    plugin_root = _resolve_dir_arg(plugin_root_arg, "plugin_root")
    repo_root = _resolve_dir_arg(repo_root_arg, "repo_root") if repo_root_arg else None

    escaping_symlinks = _scan_escaping_symlinks(plugin_root)

    always_loaded_files: list[dict[str, Any]] = []
    always_loaded_repo_bytes = 0
    if repo_root is not None:
        for rel in ROOT_INSTRUCTION_CANDIDATES:
            cand = repo_root / rel
            if cand.is_file() and not cand.is_symlink():
                data = cand.read_bytes()
                always_loaded_repo_bytes += len(data)
                always_loaded_files.append({
                    "tier": "repo_root_instruction",
                    "relpath": rel,
                    "bytes": len(data),
                    "lines": len(data.decode("utf-8", errors="replace").splitlines()),
                })

    always_loaded_manifest_bytes = 0
    for rel in MANIFEST_CANDIDATES:
        cand = plugin_root / rel
        if cand.is_file() and not cand.is_symlink():
            data = cand.read_bytes()
            always_loaded_manifest_bytes += len(data)
            always_loaded_files.append({
                "tier": "plugin_manifest",
                "relpath": rel,
                "bytes": len(data),
                "lines": len(data.decode("utf-8", errors="replace").splitlines()),
            })

    skills_container = plugin_root / "skills" if (plugin_root / "skills").is_dir() else plugin_root
    skill_dirs = sorted(
        d for d in skills_container.iterdir()
        if d.is_dir()
        and not d.is_symlink()
        and not d.name.startswith(".")
        and not d.name.startswith("v1-_")
        and (d / "SKILL.md").is_file()
        and not (d / "SKILL.md").is_symlink()
    )

    skills_report: list[dict[str, Any]] = []
    all_scripts: list[dict[str, Any]] = []
    referenced_by: dict[str, set[str]] = {}
    owned_resources: dict[str, str] = {}
    broken_links: list[dict[str, Any]] = []

    always_loaded_skill_metadata_bytes = 0
    on_demand_entry_bytes = 0
    on_demand_reference_bytes = 0
    on_demand_script_bytes = 0
    on_demand_asset_bytes = 0

    for skill_dir in skill_dirs:
        skill_name = skill_dir.name
        skill_md = skill_dir / "SKILL.md"
        skill_raw = skill_md.read_bytes()
        skill_text = skill_raw.decode("utf-8", errors="replace")
        fm = _extract_frontmatter_fields(skill_text)
        policy = _extract_openai_policy(skill_dir / "agents" / "openai.yaml")

        dmi = fm.get("disable-model-invocation", "").lower() == "true"
        model_invocable = not dmi
        meta_bytes = (
            len(fm.get("name", skill_name).encode("utf-8"))
            + len(fm.get("description", "").encode("utf-8"))
            if model_invocable
            else 0
        )
        always_loaded_skill_metadata_bytes += meta_bytes
        on_demand_entry_bytes += len(skill_raw)

        # Scan links in SKILL.md
        targets, broken = _scan_links_in_markdown(skill_md, skill_dir, plugin_root)
        broken_links.extend(broken)
        for target in targets:
            referenced_by.setdefault(target, set()).add(skill_name)

        # References
        references_list: list[dict[str, Any]] = []
        refs_dir = skill_dir / "references"
        if refs_dir.is_dir() and not refs_dir.is_symlink():
            for ref_file in sorted(refs_dir.rglob("*")):
                if not ref_file.is_file() or ref_file.is_symlink():
                    continue
                ref_raw = ref_file.read_bytes()
                ref_rel = _rel_posix(ref_file, plugin_root)
                on_demand_reference_bytes += len(ref_raw)
                owned_resources[ref_rel] = skill_name
                references_list.append({
                    "relpath": ref_rel,
                    "bytes": len(ref_raw),
                    "lines": len(ref_raw.decode("utf-8", errors="replace").splitlines()),
                })
                if ref_file.suffix.lower() == ".md":
                    r_targets, r_broken = _scan_links_in_markdown(ref_file, skill_dir, plugin_root)
                    broken_links.extend(r_broken)
                    for target in r_targets:
                        referenced_by.setdefault(target, set()).add(skill_name)

        # Scripts (static inspection only)
        scripts_list: list[dict[str, Any]] = []
        scripts_dir = skill_dir / "scripts"
        if scripts_dir.is_dir() and not scripts_dir.is_symlink():
            for script_file in sorted(scripts_dir.rglob("*")):
                if (
                    not script_file.is_file()
                    or script_file.is_symlink()
                    or "__pycache__" in script_file.parts
                    or script_file.suffix == ".pyc"
                ):
                    continue
                info = _inspect_script_static(script_file, plugin_root, skill_name)
                on_demand_script_bytes += info["bytes"]
                owned_resources[info["relpath"]] = skill_name
                scripts_list.append(info)
                all_scripts.append(info)

        # Assets
        assets_list: list[dict[str, Any]] = []
        assets_dir = skill_dir / "assets"
        if assets_dir.is_dir() and not assets_dir.is_symlink():
            for asset_file in sorted(assets_dir.rglob("*")):
                if not asset_file.is_file() or asset_file.is_symlink():
                    continue
                asset_bytes = asset_file.stat().st_size
                on_demand_asset_bytes += asset_bytes
                assets_list.append({
                    "relpath": _rel_posix(asset_file, plugin_root),
                    "bytes": asset_bytes,
                })

        skills_report.append({
            "name": skill_name,
            "relpath": _rel_posix(skill_dir, plugin_root),
            "model_invocable": model_invocable,
            "invocation_posture": policy["invocation_posture"],
            "side_effects": policy["side_effects"],
            "always_loaded_metadata_bytes": meta_bytes,
            "entry_bytes": len(skill_raw),
            "entry_lines": len(skill_text.splitlines()),
            "references": references_list,
            "scripts": scripts_list,
            "assets": assets_list,
        })

    # Shared consumers: any resource referenced by a non-owning skill or 2+ skills
    shared_consumers: dict[str, list[str]] = {}
    for target, consumers in sorted(referenced_by.items()):
        owner = owned_resources.get(target)
        external_consumers = {c for c in consumers if c != owner}
        if external_consumers or len(consumers) > 1:
            shared_consumers[target] = sorted(consumers)

    # Unreferenced local references/scripts
    unreferenced_files = sorted(
        rel for rel in owned_resources if rel not in referenced_by
    )

    # Read-write parity signals
    skills_with_validators = sorted({
        s["skill"] for s in all_scripts if "validator" in s["role_signals"]
    })
    skills_with_mutators = sorted({
        s["skill"] for s in all_scripts if "mutator" in s["role_signals"]
    })
    validator_without_writer_candidates = sorted(
        set(skills_with_validators) - set(skills_with_mutators)
    )
    scripts_missing_describe_schema = sorted(
        s["relpath"] for s in all_scripts if not s["has_describe_schema"]
    )

    return {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "plugin_root": str(plugin_root),
        "repo_root": str(repo_root) if repo_root else None,
        "skill_count": len(skills_report),
        "load_tier_totals": {
            "always_loaded_repo_bytes": always_loaded_repo_bytes,
            "always_loaded_manifest_bytes": always_loaded_manifest_bytes,
            "always_loaded_skill_metadata_bytes": always_loaded_skill_metadata_bytes,
            "always_loaded_total_bytes": (
                always_loaded_repo_bytes
                + always_loaded_manifest_bytes
                + always_loaded_skill_metadata_bytes
            ),
            "on_demand_entry_bytes": on_demand_entry_bytes,
            "on_demand_reference_bytes": on_demand_reference_bytes,
            "on_demand_script_bytes": on_demand_script_bytes,
            "on_demand_asset_bytes": on_demand_asset_bytes,
            "on_demand_total_bytes": (
                on_demand_entry_bytes
                + on_demand_reference_bytes
                + on_demand_script_bytes
                + on_demand_asset_bytes
            ),
        },
        "always_loaded_files": always_loaded_files,
        "skills": skills_report,
        "dependency_graph": {
            "shared_consumers": shared_consumers,
            "unreferenced_files": unreferenced_files,
            "broken_links": broken_links,
        },
        "read_write_parity": {
            "scripts_inventory": all_scripts,
            "skills_with_validators": skills_with_validators,
            "skills_with_mutators": skills_with_mutators,
            "validator_without_writer_candidates": validator_without_writer_candidates,
            "scripts_missing_describe_schema": scripts_missing_describe_schema,
        },
        "escaping_symlinks": escaping_symlinks,
    }


def _format_human_summary(report: dict[str, Any]) -> str:
    totals = report["load_tier_totals"]
    rwp = report["read_write_parity"]
    deps = report["dependency_graph"]
    lines = [
        f"Plugin inventory: {report['plugin_root']} ({report['skill_count']} skills)",
        (
            "Load tiers: "
            f"always-loaded={totals['always_loaded_total_bytes']}B "
            f"(repo={totals['always_loaded_repo_bytes']}B, "
            f"manifests={totals['always_loaded_manifest_bytes']}B, "
            f"skill-meta={totals['always_loaded_skill_metadata_bytes']}B) | "
            f"on-demand={totals['on_demand_total_bytes']}B "
            f"(entries={totals['on_demand_entry_bytes']}B, "
            f"refs={totals['on_demand_reference_bytes']}B, "
            f"scripts={totals['on_demand_script_bytes']}B)"
        ),
        f"Shared cross-skill resources: {len(deps['shared_consumers'])}",
        f"Unreferenced local refs/scripts: {len(deps['unreferenced_files'])}",
        f"Broken links: {len(deps['broken_links'])}",
        (
            "Read-write parity candidates (validator without writer): "
            + (", ".join(rwp["validator_without_writer_candidates"]) or "none")
        ),
    ]
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plugin_inventory.py",
        description="Deterministic read-only Agent Skills plugin surface, dependency, and parity inventory.",
    )
    parser.add_argument(
        "plugin_root",
        nargs="?",
        help="Path to the plugin root directory (containing skills/ or skill folders).",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Optional repository root to include always-loaded root instruction files (AGENTS.md, CLAUDE.md).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    parser.add_argument(
        "--describe-schema",
        action="store_true",
        help="Print machine-readable JSON schema and exit 0.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_USAGE_OR_ROOT_ERROR

    if args.describe_schema:
        print(json.dumps(describe_schema(), indent=2))
        return EXIT_OK

    if not args.plugin_root:
        err = InventoryError(
            "missing_plugin_root",
            "<cli>",
            "Missing required positional argument: <plugin_root>.",
            "Pass the plugin root directory or run with --describe-schema.",
        )
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return EXIT_USAGE_OR_ROOT_ERROR

    try:
        report = build_inventory(args.plugin_root, args.repo_root)
    except InventoryError as err:
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return EXIT_USAGE_OR_ROOT_ERROR

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_human_summary(report))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
