#!/usr/bin/env python3
"""Read-only, stdlib-only Agent Skills plugin architecture inventory.

Enumerates a plugin package deterministically without executing inspected scripts:
  - Complete source-file byte counts split by load tier (always-loaded vs. on-demand)
    plus separate per-host (Claude / Codex) skill-listing metadata byte estimates
  - Skill catalog with parsed YAML frontmatter, invocation posture, and side effects
  - Local reference/script dependency edges, cross-skill shared consumers,
    files not matched by static scan, and broken or escaping links
  - Static script inspection for `--describe-schema` CLI wiring and read-write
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
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any


SCHEMA_VERSION = "1.1"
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
SCRIPT_EXTENSIONS = frozenset({".py", ".sh", ".rb", ".js", ".mjs", ".cjs", ".ts"})

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
PROSE_RESOURCE_RE = re.compile(r"`((?:references?|scripts|assets)/[^`\s]+)`")
PROSE_RESOURCE_ACTION_RE = re.compile(
    r"\b(read|run|use|load|loading|open|see|consult|follow|following|invoke|execute|helper|script|starting point)\b",
    re.I,
)
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
SKILL_VAR_RESOURCE_RE = re.compile(
    r"\$\{?SKILL_(?:ROOT|DIR)\}?/((?:references?|scripts|assets|[A-Za-z0-9._-]+\.(?:sh|py|rb|js|ts))(?:/[A-Za-z0-9._/-]+)?)"
)

VALIDATOR_NAME_RE = re.compile(r"(?:^|[-_])(lint|check|validat|audit|verify)", re.I)
MUTATOR_NAME_RE = re.compile(r"(?:^|[-_])(ops|init|scaffold|render|build|write|mutat|upsert|sync|generat|convert)", re.I)
# Require CLI option or subcommand wiring (not bare function definitions or prose)
DESCRIBE_SCHEMA_CLI_RE = re.compile(
    r"""add_argument\(\s*["']--describe-schema["']"""
    r"""|add_parser\(\s*["']describe-schema["']"""
    r"""|["']--describe-schema["']\s+in\s+(?:sys\.argv|argv|args)"""
    r"""|^\s*(?:-[A-Za-z]\s*\|\s*)?--describe-schema\s*\)""",
    re.M,
)
VALIDATOR_CONTENT_RE = re.compile(r"\bdef (?:validate_|lint_|check_)|['\"]validation_error['\"]")
MUTATOR_CONTENT_RE = re.compile(
    r"""os\.replace\(|NamedTemporaryFile\(|\.write_text\(|\.write_bytes\(|add_argument\(\s*["']--dry-run["']|add_parser\(\s*["'](?:init|upsert|build|record|rebind|scaffold)"""
)
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+\.?([A-Za-z_][A-Za-z0-9_]*)\s+import|import\s+([A-Za-z_][A-Za-z0-9_]*))", re.M)
SH_SOURCE_OR_EXEC_RE = re.compile(r"""(?:source|\.|bash|sh|python3?)\s+["']?[^"'\s]*?([A-Za-z0-9._-]+\.(?:sh|py|rb))["']?""")
SIBLING_FILENAME_RE = re.compile(r"""["']([A-Za-z0-9._-]+\.(?:sh|py|rb|md))["']""")


def _load_lint_yaml_helpers():
    """Reuse packaged stdlib YAML parser from sibling v1-skilling-it without writing .pyc."""
    lint_path = Path(__file__).resolve().parents[2] / "v1-skilling-it" / "scripts" / "lint_skill.py"
    if not lint_path.is_file():
        return None
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("v1_bigxtha_lint_skill_yaml", lint_path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None
    finally:
        sys.dont_write_bytecode = prev


_LINT_MOD = _load_lint_yaml_helpers()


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


class _JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise InventoryError(
            "invalid_argument",
            "<cli>",
            message,
            "Run 'plugin_inventory.py --help' or 'plugin_inventory.py --describe-schema'.",
        )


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
            "plugin_shared_files",
            "skills",
            "dependency_graph",
            "read_write_parity",
            "escaping_symlinks",
        ],
        "load_tier_notes": (
            "Source-file byte totals (on_demand_* and always_loaded_repo/manifest_bytes) "
            "sum exact on-disk bytes of all contained packaged files. "
            "always_loaded_claude_metadata_bytes and always_loaded_codex_metadata_bytes "
            "are per-host listing estimates derived from parsed frontmatter name + description "
            "and each host's invocation flag."
        ),
        "static_scan_scope": (
            "dependency_graph.unreferenced_by_static_scan lists owned files not matched by "
            "Markdown links, imperative/table resource references, $SKILL_ROOT/$SKILL_DIR "
            "paths, or static sibling script imports. Unmatched does not prove a file is unused."
        ),
        "read_write_parity_note": (
            "Script role signals ('validator', 'mutator', 'helper'), CLI '--describe-schema' "
            "wiring detection, and 'validator_without_writer_candidates' are static architectural "
            "review signals; confirm semantically before acting."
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


def _is_contained_entry(path: Path, root: Path) -> bool:
    """Verify path and all ancestors inside root do not escape root via symlink."""
    cur = path
    while True:
        if cur.is_symlink():
            resolved = Path(os.path.realpath(cur))
            if not _is_within(resolved, root):
                return False
        if cur == root or cur == cur.parent:
            break
        if not _is_within(cur, root):
            return False
        cur = cur.parent
    if path.exists():
        resolved = Path(os.path.realpath(path))
        if not _is_within(resolved, root):
            return False
    return True


def _safe_regular_file(path: Path, root: Path) -> bool:
    if not _is_contained_entry(path, root):
        return False
    if path.is_symlink() or not path.exists():
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode)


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


def _parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse SKILL.md frontmatter using the packaged YAML parser (handles folded scalars & comments)."""
    if _LINT_MOD is not None:
        fm_text, _body, start_line = _LINT_MOD._extract_frontmatter(text)
        if fm_text is None:
            return {}
        try:
            data, _lines = _LINT_MOD.parse_yaml(fm_text, start_line=start_line)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    # Minimal fallback if run outside the plugin package
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, Any] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#") or line[0].isspace() or ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        val = raw_val.strip().split(" #", 1)[0].strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        if val.lower() == "true":
            fields[key.strip()] = True
        elif val.lower() == "false":
            fields[key.strip()] = False
        else:
            fields[key.strip()] = val
    return fields


def _extract_openai_policy(openai_path: Path, plugin_root: Path) -> dict[str, Any]:
    """Extract policy fields from agents/openai.yaml; surface unreadable adapters as unknown."""
    result: dict[str, Any] = {
        "present": False,
        "policy_status": "missing",
        "invocation_posture": None,
        "allow_implicit_invocation": None,
        "side_effects": [],
    }
    if not _safe_regular_file(openai_path, plugin_root):
        return result
    result["present"] = True
    try:
        text = openai_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        result["policy_status"] = "unreadable"
        result["side_effects"] = None
        return result

    if _LINT_MOD is not None:
        try:
            data, _ = _LINT_MOD.parse_yaml(text, start_line=1)
        except Exception:
            result["policy_status"] = "unreadable"
            result["side_effects"] = None
            return result
        if not isinstance(data, dict):
            result["policy_status"] = "unreadable"
            result["side_effects"] = None
            return result
        result["policy_status"] = "ok"
        if "policy" in data and data["policy"] is not None:
            policy = data["policy"]
            if not isinstance(policy, dict):
                result["policy_status"] = "unreadable"
                result["side_effects"] = None
                return result
            if isinstance(policy.get("invocation_posture"), str):
                result["invocation_posture"] = policy["invocation_posture"]
            if isinstance(policy.get("allow_implicit_invocation"), bool):
                result["allow_implicit_invocation"] = policy["allow_implicit_invocation"]
            se = policy.get("side_effects")
            if isinstance(se, list):
                result["side_effects"] = [str(x) for x in se if str(x).strip()]
            elif se is not None:
                result["policy_status"] = "unreadable"
                result["side_effects"] = None
        return result
    result["policy_status"] = "unreadable"
    result["side_effects"] = None
    return result


def _scan_links_in_markdown(
    md_path: Path,
    skill_dir: Path,
    plugin_root: Path,
    skill_root_files: set[str],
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

        candidates: list[tuple[Path, str, bool]] = []
        if fence_char is None:
            cleaned = _strip_inline_code(line)
            for match in LINK_RE.finditer(cleaned):
                raw_target = match.group(1).strip()
                if raw_target.startswith("<") and raw_target.endswith(">"):
                    raw_target = raw_target[1:-1].strip()
                else:
                    raw_target = raw_target.split(None, 1)[0] if raw_target else ""
                target = raw_target.split("#", 1)[0]
                if not target or SCHEME_RE.match(target):
                    continue
                candidates.append((md_path.parent, target, True))

            if PROSE_RESOURCE_ACTION_RE.search(line):
                for match in PROSE_RESOURCE_RE.finditer(line):
                    rel_match = match.group(1)
                    # Only references/ and scripts/ are strict input dependencies; assets/ may be generated outputs
                    is_strict_input = not rel_match.startswith("assets/")
                    candidates.append((skill_dir, rel_match, is_strict_input))
            elif TABLE_ROW_RE.match(line):
                for match in PROSE_RESOURCE_RE.finditer(line):
                    candidates.append((skill_dir, match.group(1), False))

            # Match backticked or ./ skill-root script names owned by this skill
            for root_fname in skill_root_files:
                if f"`{root_fname}`" in line or f"./{root_fname}" in line or f"/{root_fname}" in line:
                    candidates.append((skill_dir, root_fname, False))

        for match in SKILL_VAR_RESOURCE_RE.finditer(line):
            candidates.append((skill_dir, match.group(1), True))

        for base_dir, rel_target, strict_broken in candidates:
            lexical = Path(os.path.normpath(str(base_dir / rel_target)))
            if not _is_within(lexical, plugin_root):
                if strict_broken:
                    broken.append({
                        "source": _rel_posix(md_path, plugin_root),
                        "line": line_no,
                        "target": rel_target,
                        "reason": "escapes_plugin_root",
                    })
                continue
            if not lexical.exists() and not lexical.is_symlink():
                if strict_broken:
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
            if real_target.exists():
                resolved_targets.add(_rel_posix(real_target, plugin_root))

    return sorted(resolved_targets), broken


def _scan_script_sibling_refs(
    script_path: Path,
    skill_scripts_by_name: dict[str, str],
) -> set[str]:
    """Statically detect sibling helper scripts imported or invoked by script_path."""
    try:
        text = script_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()

    found: set[str] = set()
    for m in PY_IMPORT_RE.finditer(text):
        mod_name = m.group(1) or m.group(2)
        if mod_name:
            cand = f"{mod_name}.py"
            if cand in skill_scripts_by_name:
                found.add(skill_scripts_by_name[cand])
    for m in SH_SOURCE_OR_EXEC_RE.finditer(text):
        fname = m.group(1)
        if fname in skill_scripts_by_name:
            found.add(skill_scripts_by_name[fname])
    for m in SIBLING_FILENAME_RE.finditer(text):
        fname = m.group(1)
        if fname in skill_scripts_by_name:
            found.add(skill_scripts_by_name[fname])
    return found


def _inspect_script_static(script_path: Path, plugin_root: Path, skill_name: str) -> dict[str, Any]:
    """Inspect a script statically (never executes it) for schema CLI wiring & read-write signals."""
    st = os.lstat(script_path)
    raw = script_path.read_bytes()
    try:
        text = raw.decode("utf-8")
        lines = len(text.splitlines())
    except UnicodeDecodeError:
        text = ""
        lines = 0

    name = script_path.name
    has_describe_schema = bool(DESCRIBE_SCHEMA_CLI_RE.search(text))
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
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d.startswith(".") or d.startswith("v1-_") or d == "__pycache__":
                continue
            entry = dp / d
            if entry.is_symlink():
                resolved = Path(os.path.realpath(entry))
                if not _is_within(resolved, root):
                    escaping.append({
                        "path": _rel_posix(entry, root),
                        "target": os.readlink(entry),
                    })
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for f in sorted(filenames):
            entry = dp / f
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
    always_loaded_plugin_relpaths: set[str] = set()
    always_loaded_repo_bytes = 0
    if repo_root is not None:
        for rel in ROOT_INSTRUCTION_CANDIDATES:
            cand = repo_root / rel
            if _safe_regular_file(cand, repo_root):
                data = cand.read_bytes()
                always_loaded_repo_bytes += len(data)
                if _is_within(cand, plugin_root):
                    always_loaded_plugin_relpaths.add(_rel_posix(cand, plugin_root))
                always_loaded_files.append({
                    "tier": "repo_root_instruction",
                    "relpath": rel,
                    "bytes": len(data),
                    "lines": len(data.decode("utf-8", errors="replace").splitlines()),
                })

    always_loaded_manifest_bytes = 0
    manifest_relpaths: set[str] = set()
    for rel in MANIFEST_CANDIDATES:
        cand = plugin_root / rel
        if _safe_regular_file(cand, plugin_root):
            data = cand.read_bytes()
            always_loaded_manifest_bytes += len(data)
            manifest_relpaths.add(rel)
            always_loaded_files.append({
                "tier": "plugin_manifest",
                "relpath": rel,
                "bytes": len(data),
                "lines": len(data.decode("utf-8", errors="replace").splitlines()),
            })

    # Discover skills strictly inside contained directory boundaries first
    skills_dir_cand = plugin_root / "skills"
    has_skills_subdir = (
        skills_dir_cand.exists()
        and not skills_dir_cand.is_symlink()
        and skills_dir_cand.is_dir()
        and _is_contained_entry(skills_dir_cand, plugin_root)
    )
    skill_dirs: list[Path] = []
    if skills_dir_cand.exists() or skills_dir_cand.is_symlink():
        if has_skills_subdir:
            skills_container = skills_dir_cand
        else:
            skills_container = None
    else:
        skills_container = plugin_root

    if skills_container is not None and _is_contained_entry(skills_container, plugin_root):
        for entry in sorted(skills_container.iterdir()):
            if entry.is_symlink() or not entry.is_dir():
                continue
            if entry.name.startswith(".") or entry.name.startswith("v1-_"):
                continue
            if not _is_contained_entry(entry, plugin_root):
                continue
            if _safe_regular_file(entry / "SKILL.md", plugin_root):
                skill_dirs.append(entry)

    skill_dir_set = set(skill_dirs)

    # Enumerate plugin-level shared files outside skill directories (works for both standard & flat layouts)
    plugin_shared_files: list[dict[str, Any]] = []
    on_demand_plugin_shared_bytes = 0
    for dirpath, dirnames, filenames in os.walk(plugin_root, followlinks=False):
        dp = Path(dirpath)
        if dp in skill_dir_set or (has_skills_subdir and dp == skills_dir_cand):
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith(".")
            and not d.startswith("v1-_")
            and d != "__pycache__"
            and (dp / d) not in skill_dir_set
            and not (has_skills_subdir and (dp / d) == skills_dir_cand)
            and not (dp / d).is_symlink()
            and _is_contained_entry(dp / d, plugin_root)
        )
        for fname in sorted(filenames):
            if fname.startswith(".") or fname.endswith(".pyc"):
                continue
            fpath = dp / fname
            if not _safe_regular_file(fpath, plugin_root):
                continue
            rel = _rel_posix(fpath, plugin_root)
            if rel in manifest_relpaths or rel in always_loaded_plugin_relpaths:
                continue
            fbytes = fpath.stat().st_size
            on_demand_plugin_shared_bytes += fbytes
            plugin_shared_files.append({"relpath": rel, "bytes": fbytes})

    skills_report: list[dict[str, Any]] = []
    all_scripts: list[dict[str, Any]] = []
    referenced_by: dict[str, set[str]] = {}
    file_owners: dict[str, str] = {}
    owned_resources: dict[str, str] = {}
    broken_links: list[dict[str, Any]] = []

    always_loaded_claude_metadata_bytes = 0
    always_loaded_codex_metadata_bytes = 0
    always_loaded_skill_metadata_bytes = 0
    on_demand_entry_bytes = 0
    on_demand_metadata_file_bytes = 0
    on_demand_reference_bytes = 0
    on_demand_script_bytes = 0
    on_demand_asset_bytes = 0
    on_demand_other_bytes = 0

    for skill_dir in skill_dirs:
        skill_name = skill_dir.name
        skill_md = skill_dir / "SKILL.md"
        skill_raw = skill_md.read_bytes()
        skill_text = skill_raw.decode("utf-8", errors="replace")
        fm = _parse_frontmatter(skill_text)
        policy = _extract_openai_policy(skill_dir / "agents" / "openai.yaml", plugin_root)

        claude_invocable = fm.get("disable-model-invocation") is not True
        if policy["policy_status"] == "unreadable":
            codex_invocable: bool | None = None
        else:
            codex_invocable = policy["allow_implicit_invocation"] is not False
        if claude_invocable or codex_invocable is True:
            model_invocable: bool | None = True
        elif codex_invocable is None:
            model_invocable = None
        else:
            model_invocable = False

        fm_name = fm.get("name") if isinstance(fm.get("name"), str) else skill_name
        fm_desc = fm.get("description") if isinstance(fm.get("description"), str) else ""
        raw_meta_bytes = len(fm_name.encode("utf-8")) + len(fm_desc.encode("utf-8"))

        claude_meta_bytes = raw_meta_bytes if claude_invocable else 0
        codex_meta_bytes = raw_meta_bytes if codex_invocable is True else 0
        meta_bytes = max(claude_meta_bytes, codex_meta_bytes)

        always_loaded_claude_metadata_bytes += claude_meta_bytes
        always_loaded_codex_metadata_bytes += codex_meta_bytes
        always_loaded_skill_metadata_bytes += meta_bytes
        on_demand_entry_bytes += len(skill_raw)

        # Walk ALL regular contained files inside skill_dir so zero packaged bytes are omitted
        references_list: list[dict[str, Any]] = []
        scripts_list: list[dict[str, Any]] = []
        assets_list: list[dict[str, Any]] = []
        other_list: list[dict[str, Any]] = []
        md_files_to_scan: list[Path] = [skill_md]
        skill_root_files: set[str] = set()
        skill_scripts_by_name: dict[str, str] = {}
        skill_script_paths: list[Path] = []

        for dirpath, dirnames, filenames in os.walk(skill_dir, followlinks=False):
            dp = Path(dirpath)
            dirnames[:] = sorted(
                d for d in dirnames
                if not d.startswith(".")
                and d != "__pycache__"
                and not (dp / d).is_symlink()
                and _is_contained_entry(dp / d, plugin_root)
            )
            for fname in sorted(filenames):
                if fname.startswith(".") or fname.endswith(".pyc"):
                    continue
                fpath = dp / fname
                if not _safe_regular_file(fpath, plugin_root):
                    continue
                rel_in_skill = fpath.relative_to(skill_dir).as_posix()
                rel_in_plugin = _rel_posix(fpath, plugin_root)

                if rel_in_skill == "SKILL.md":
                    file_owners[rel_in_plugin] = skill_name
                    continue
                if rel_in_skill == "agents/openai.yaml":
                    file_owners[rel_in_plugin] = skill_name
                    on_demand_metadata_file_bytes += fpath.stat().st_size
                    continue

                top_part = fpath.relative_to(skill_dir).parts[0]
                if len(fpath.relative_to(skill_dir).parts) == 1:
                    skill_root_files.add(fname)

                file_owners[rel_in_plugin] = skill_name
                owned_resources[rel_in_plugin] = skill_name

                if top_part in ("references", "reference"):
                    fraw = fpath.read_bytes()
                    on_demand_reference_bytes += len(fraw)
                    references_list.append({
                        "relpath": rel_in_plugin,
                        "bytes": len(fraw),
                        "lines": len(fraw.decode("utf-8", errors="replace").splitlines()),
                    })
                    if fpath.suffix.lower() == ".md":
                        md_files_to_scan.append(fpath)
                elif top_part == "scripts" or (
                    len(fpath.relative_to(skill_dir).parts) == 1
                    and (
                        fpath.suffix.lower() in SCRIPT_EXTENSIONS
                        or bool(os.lstat(fpath).st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
                    )
                ):
                    info = _inspect_script_static(fpath, plugin_root, skill_name)
                    on_demand_script_bytes += info["bytes"]
                    scripts_list.append(info)
                    all_scripts.append(info)
                    skill_scripts_by_name[fpath.name] = rel_in_plugin
                    skill_script_paths.append(fpath)
                elif top_part == "assets":
                    fbytes = fpath.stat().st_size
                    on_demand_asset_bytes += fbytes
                    assets_list.append({"relpath": rel_in_plugin, "bytes": fbytes})
                else:
                    fbytes = fpath.stat().st_size
                    on_demand_other_bytes += fbytes
                    other_list.append({"relpath": rel_in_plugin, "bytes": fbytes})
                    if fpath.suffix.lower() == ".md":
                        md_files_to_scan.append(fpath)

        # Scan all markdown files in this skill for links/references
        for md_file in md_files_to_scan:
            targets, broken = _scan_links_in_markdown(md_file, skill_dir, plugin_root, skill_root_files)
            broken_links.extend(broken)
            for target in targets:
                referenced_by.setdefault(target, set()).add(skill_name)

        # Propagate static sibling imports/invocations among this skill's scripts
        for sp in skill_script_paths:
            for sib_rel in _scan_script_sibling_refs(sp, skill_scripts_by_name):
                referenced_by.setdefault(sib_rel, set()).add(skill_name)

        skills_report.append({
            "name": skill_name,
            "relpath": _rel_posix(skill_dir, plugin_root),
            "model_invocable": model_invocable,
            "claude_model_invocable": claude_invocable,
            "codex_model_invocable": codex_invocable,
            "policy_status": policy["policy_status"],
            "invocation_posture": policy["invocation_posture"],
            "side_effects": policy["side_effects"],
            "always_loaded_metadata_bytes": meta_bytes,
            "estimated_claude_metadata_bytes": claude_meta_bytes,
            "estimated_codex_metadata_bytes": codex_meta_bytes,
            "entry_bytes": len(skill_raw),
            "entry_lines": len(skill_text.splitlines()),
            "references": references_list,
            "scripts": scripts_list,
            "assets": assets_list,
            "other_files": other_list,
        })

    # Shared consumers: any resource referenced by a non-owning skill or 2+ skills
    shared_consumers: dict[str, list[str]] = {}
    for target, consumers in sorted(referenced_by.items()):
        owner = file_owners.get(target)
        external_consumers = {c for c in consumers if c != owner}
        if external_consumers or len(consumers) > 1:
            shared_consumers[target] = sorted(consumers)

    # Owned files not matched by static scan (explicitly scoped; not proof of dead code)
    unreferenced_by_static_scan = sorted(
        rel for rel in owned_resources if rel not in referenced_by
    )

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

    on_demand_total = (
        on_demand_entry_bytes
        + on_demand_metadata_file_bytes
        + on_demand_reference_bytes
        + on_demand_script_bytes
        + on_demand_asset_bytes
        + on_demand_other_bytes
        + on_demand_plugin_shared_bytes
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
            "always_loaded_claude_metadata_bytes": always_loaded_claude_metadata_bytes,
            "always_loaded_codex_metadata_bytes": always_loaded_codex_metadata_bytes,
            "always_loaded_total_bytes": (
                always_loaded_repo_bytes
                + always_loaded_manifest_bytes
                + always_loaded_skill_metadata_bytes
            ),
            "on_demand_entry_bytes": on_demand_entry_bytes,
            "on_demand_metadata_file_bytes": on_demand_metadata_file_bytes,
            "on_demand_reference_bytes": on_demand_reference_bytes,
            "on_demand_script_bytes": on_demand_script_bytes,
            "on_demand_asset_bytes": on_demand_asset_bytes,
            "on_demand_other_bytes": on_demand_other_bytes,
            "on_demand_plugin_shared_bytes": on_demand_plugin_shared_bytes,
            "on_demand_total_bytes": on_demand_total,
        },
        "always_loaded_files": always_loaded_files,
        "plugin_shared_files": plugin_shared_files,
        "skills": skills_report,
        "dependency_graph": {
            "shared_consumers": shared_consumers,
            "unreferenced_by_static_scan": unreferenced_by_static_scan,
            "static_scan_scope": "markdown_links_and_directives_plus_sibling_script_imports",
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
            f"claude-meta~={totals['always_loaded_claude_metadata_bytes']}B, "
            f"codex-meta~={totals['always_loaded_codex_metadata_bytes']}B) | "
            f"on-demand={totals['on_demand_total_bytes']}B "
            f"(entries={totals['on_demand_entry_bytes']}B, "
            f"refs={totals['on_demand_reference_bytes']}B, "
            f"scripts={totals['on_demand_script_bytes']}B, "
            f"metadata={totals['on_demand_metadata_file_bytes']}B, "
            f"shared={totals['on_demand_plugin_shared_bytes']}B, "
            f"other={totals['on_demand_other_bytes']}B)"
        ),
        f"Shared cross-skill resources: {len(deps['shared_consumers'])}",
        f"Unreferenced by static scan (not proof of dead code): {len(deps['unreferenced_by_static_scan'])}",
        f"Broken links: {len(deps['broken_links'])}",
        (
            "Read-write parity candidates (validator without writer): "
            + (", ".join(rwp["validator_without_writer_candidates"]) or "none")
        ),
    ]
    return "\n".join(lines)


def _build_parser() -> _JsonArgumentParser:
    parser = _JsonArgumentParser(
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
    except InventoryError as err:
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return EXIT_USAGE_OR_ROOT_ERROR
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
