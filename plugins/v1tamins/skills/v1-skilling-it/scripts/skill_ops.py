#!/usr/bin/env python3
"""Stdlib-only Agent Skill inspector, scaffolder, and paired-metadata mutator.

Provides deterministic write-path parity alongside sibling `lint_skill.py`:
  - `inspect`: read current frontmatter, agents/openai.yaml, SHA-256 digests, and lint status
  - `init`: deterministically scaffold a new skill (SKILL.md + optional agents/openai.yaml)
  - `upsert-metadata`: update SKILL.md frontmatter and/or agents/openai.yaml while preserving
    the SKILL.md body verbatim, keeping cross-host posture fields in lockstep, and enforcing
    optimistic concurrency via `expected_digests`
  - `--describe-schema`: print the live write-mode JSON schema derived from `lint_skill.py`

Exit codes:
  0  Success (or --describe-schema)
  1  Validation, schema, posture parity, or optimistic-concurrency conflict error
  2  CLI usage, missing/unreadable path, or path-containment error
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from typing import Any


SCHEMA_VERSION = "1.0"
EXIT_OK = 0
EXIT_VALIDATION_OR_CONFLICT = 1
EXIT_USAGE_OR_ROOT_ERROR = 2

OPERATIONS = ("inspect", "init", "upsert-metadata")
REQUEST_INPUT_MODES = ("file_path", "stdin_dash", "inline_json")

POSTURE_PARITY_RULES = {
    "explicit_only": {
        "allow_implicit_invocation": False,
        "disable_model_invocation": True,
        "allow_side_effects": True,
    },
    "selective_implicit": {
        "allow_implicit_invocation": True,
        "disable_model_invocation": False,
        "allow_side_effects": True,
    },
    "implicit": {
        "allow_implicit_invocation": True,
        "disable_model_invocation": False,
        "allow_side_effects": False,
    },
}

ERROR_CODES = {
    "invalid_argument": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Invalid CLI argument or missing required flag."},
    "invalid_request_json": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Request payload could not be read or parsed as a JSON object."},
    "path_escapes_root": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Target path or symlink resolves outside the allowed root."},
    "path_not_found": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Required skill directory or root path does not exist."},
    "path_not_directory": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Target path is not a directory."},
    "non_regular_file": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Target file is not a regular file."},
    "io_error": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "File read or atomic write failed."},
    "target_already_exists": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "init refuses to overwrite an existing skill file."},
    "conflict_digest_mismatch": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "On-disk SHA-256 digest does not match expected_digests (optimistic concurrency conflict)."},
    "invalid_payload": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Request payload violates schema or field type requirements."},
    "posture_parity_conflict": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Requested invocation_posture conflicts with disable-model-invocation, allow_implicit_invocation, or side_effects."},
    "validation_failed": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Staged or written skill failed lint_skill.py validation."},
}

_YAML_SPECIAL_SCALARS = frozenset({
    "", "true", "false", "null", "~", "yes", "no", "on", "off",
})
_YAML_NUMBER_RE = re.compile(r"^[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")
_YAML_SAFE_BARE_RE = re.compile(r"^[A-Za-z0-9._/@+-]+$")


def _load_lint_module():
    lint_path = Path(__file__).resolve().with_name("lint_skill.py")
    spec = importlib.util.spec_from_file_location("v1_skilling_it_lint_skill", lint_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load sibling lint_skill.py at {lint_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lint_mod = _load_lint_module()


class OpsError(Exception):
    """Structured fail-closed error for skill operations."""

    def __init__(
        self,
        code: str,
        path: str,
        message: str,
        action: str,
        *,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.path = path
        self.message = message
        self.action = action
        self.exit_code = (
            exit_code
            if exit_code is not None
            else ERROR_CODES.get(code, {}).get("exit_code", EXIT_VALIDATION_OR_CONFLICT)
        )
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        err: dict[str, Any] = {
            "code": self.code,
            "path": self.path,
            "message": self.message,
            "action": self.action,
        }
        if self.details:
            err["details"] = self.details
        return {"ok": False, "error": err}


def describe_schema() -> dict[str, Any]:
    """Return the live machine-readable write-path contract derived from lint_skill.py."""
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "skill_ops",
        "operations": list(OPERATIONS),
        "valid_hosts": list(lint_mod.VALID_HOSTS),
        "request_input_modes": {
            "flag": "--request",
            "accepted": list(REQUEST_INPUT_MODES),
            "file_path": "Path to a UTF-8 JSON object file.",
            "stdin_dash": "Pass '-' to read a UTF-8 JSON object from stdin.",
            "inline_json": "Pass an inline JSON object string starting with '{'.",
        },
        "write_mode_invariants": {
            "optimistic_concurrency": {
                "field": "expected_digests",
                "applies_to": ["upsert-metadata"],
                "description": (
                    "Optional mapping of relative file paths ('SKILL.md', 'agents/openai.yaml') to "
                    "expected SHA-256 hex digests (or null to require absence). Fails closed with "
                    "'conflict_digest_mismatch' if on-disk state drifted."
                ),
            },
            "dry_run": {
                "flag": "--dry-run",
                "description": "Stages, validates, and returns receipt without modifying disk.",
            },
            "idempotent_upsert": {
                "applies_to": ["upsert-metadata"],
                "description": "No-op updates return ok=true with changed_paths=[] and current digests.",
            },
            "atomic_writes": True,
            "pre_commit_lint": True,
            "preserve_skill_body_on_upsert": True,
            "posture_parity": POSTURE_PARITY_RULES,
        },
        "payload_schemas": {
            "init": {
                "required": ["description"],
                "optional": [
                    "name",
                    "body",
                    "frontmatter",
                    "openai",
                    "invocation_posture",
                    "side_effects",
                ],
                "notes": (
                    "'name' defaults to the target directory basename and must match it. "
                    "When --host is 'openai' or 'all' (or 'openai' is supplied), agents/openai.yaml "
                    "must provide interface.{display_name, short_description, default_prompt}."
                ),
            },
            "upsert-metadata": {
                "optional": [
                    "frontmatter",
                    "unset_frontmatter",
                    "openai",
                    "invocation_posture",
                    "side_effects",
                    "expected_digests",
                ],
                "notes": (
                    "Merges provided frontmatter and openai keys into existing files, preserves "
                    "the SKILL.md body verbatim, and synchronizes invocation_posture parity "
                    "between SKILL.md and agents/openai.yaml."
                ),
            },
        },
        "receipt_fields": [
            "ok",
            "operation",
            "dry_run",
            "host",
            "skill_dir",
            "changed_paths",
            "digests",
            "lint",
        ],
        "exit_codes": {
            "ok": EXIT_OK,
            "validation_or_conflict": EXIT_VALIDATION_OR_CONFLICT,
            "usage_or_root_error": EXIT_USAGE_OR_ROOT_ERROR,
        },
        "error_codes": ERROR_CODES,
        "lint_schema": lint_mod.describe_schema("all"),
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _sha256_file(path: Path) -> str | None:
    if not path.exists() and not path.is_symlink():
        return None
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise OpsError(
            "non_regular_file",
            str(path),
            f"Expected a regular file at '{path}'.",
            "Replace non-regular file or symlink before running skill_ops.",
        )
    return _sha256_bytes(path.read_bytes())


def _resolve_root_and_skill_dir(
    skill_dir_arg: str,
    root_arg: str | None,
    *,
    must_exist: bool,
) -> tuple[Path, Path]:
    """Validate path containment without following escaping symlinks."""
    raw_skill = Path(skill_dir_arg)
    if ".." in raw_skill.parts:
        raise OpsError(
            "path_escapes_root",
            skill_dir_arg,
            f"Path '{skill_dir_arg}' contains '..' traversal segments.",
            "Pass a normalized skill directory path without '..' segments.",
        )

    if root_arg is not None:
        raw_root = Path(root_arg)
        if not raw_root.exists():
            raise OpsError(
                "path_not_found",
                root_arg,
                f"Allowed root '{root_arg}' does not exist.",
                "Pass an existing directory to --root.",
            )
        if not raw_root.is_dir():
            raise OpsError(
                "path_not_directory",
                root_arg,
                f"Allowed root '{root_arg}' is not a directory.",
                "Pass a directory path to --root.",
            )
        allowed_root = Path(os.path.realpath(raw_root))
    else:
        allowed_root = None

    # Inspect symlinks on the target path itself when present
    if raw_skill.is_symlink():
        resolved_target = Path(os.path.realpath(raw_skill))
        check_root = allowed_root or lint_mod._detect_allowed_root(resolved_target)
        if not lint_mod._is_within(resolved_target, check_root):
            raise OpsError(
                "path_escapes_root",
                skill_dir_arg,
                f"Skill path '{skill_dir_arg}' is a symlink resolving outside '{check_root}'.",
                "Use a canonical directory path inside the allowed root.",
            )

    if must_exist:
        if not raw_skill.exists():
            raise OpsError(
                "path_not_found",
                skill_dir_arg,
                f"Skill directory '{skill_dir_arg}' does not exist.",
                "Pass an existing skill directory or use 'init' to scaffold a new one.",
            )
        if not raw_skill.is_dir():
            raise OpsError(
                "path_not_directory",
                skill_dir_arg,
                f"Target '{skill_dir_arg}' is not a directory.",
                "Pass the skill directory containing SKILL.md.",
            )
        skill_dir_real = Path(os.path.realpath(raw_skill))
    else:
        # Parent may or may not exist yet; resolve deepest existing ancestor to catch escaping symlinks
        abs_skill = raw_skill if raw_skill.is_absolute() else (Path.cwd() / raw_skill)
        existing_ancestor = abs_skill
        tail_parts: list[str] = []
        while not existing_ancestor.exists() and not existing_ancestor.is_symlink():
            if existing_ancestor == existing_ancestor.parent:
                break
            tail_parts.append(existing_ancestor.name)
            existing_ancestor = existing_ancestor.parent
        resolved_ancestor = Path(os.path.realpath(existing_ancestor))
        skill_dir_real = resolved_ancestor
        for part in reversed(tail_parts):
            skill_dir_real = skill_dir_real / part
        if skill_dir_real.exists() and not skill_dir_real.is_dir():
            raise OpsError(
                "path_not_directory",
                skill_dir_arg,
                f"Target '{skill_dir_arg}' already exists and is not a directory.",
                "Choose a directory path for the new skill.",
            )

    effective_root = allowed_root or lint_mod._detect_allowed_root(skill_dir_real)
    if not lint_mod._is_within(skill_dir_real, effective_root):
        raise OpsError(
            "path_escapes_root",
            skill_dir_arg,
            f"Resolved skill directory '{skill_dir_real}' escapes allowed root '{effective_root}'.",
            "Pass a skill directory inside --root or adjust --root to the authorized Canonical Source.",
        )

    return skill_dir_real, effective_root


def _check_regular_contained(path: Path, allowed_root: Path, *, allow_missing: bool) -> None:
    """Verify a target file path is inside allowed_root and not a symlink or device."""
    parent = path.parent
    if parent.exists() or parent.is_symlink():
        if parent.is_symlink():
            raise OpsError(
                "path_escapes_root",
                str(parent),
                f"Parent directory '{parent}' is a symlink.",
                "Replace symlinked subdirectories with real directories inside the skill root.",
            )
        parent_real = Path(os.path.realpath(parent))
        if not lint_mod._is_within(parent_real, allowed_root):
            raise OpsError(
                "path_escapes_root",
                str(parent),
                f"Parent directory '{parent}' resolves outside '{allowed_root}'.",
                "Keep all skill files inside the allowed root.",
            )

    if path.is_symlink():
        raise OpsError(
            "path_escapes_root",
            str(path),
            f"Target file '{path}' is a symlink; refusing to read or overwrite through symlink.",
            "Replace the symlink with a regular file inside the skill directory.",
        )
    if not path.exists():
        if allow_missing:
            return
        raise OpsError(
            "path_not_found",
            str(path),
            f"Required file '{path}' does not exist.",
            "Create the skill with 'init' or verify the target path.",
        )
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode):
        raise OpsError(
            "non_regular_file",
            str(path),
            f"Target '{path}' is not a regular file.",
            "Ensure SKILL.md and agents/openai.yaml are regular UTF-8 files.",
        )
    file_real = Path(os.path.realpath(path))
    if not lint_mod._is_within(file_real, allowed_root):
        raise OpsError(
            "path_escapes_root",
            str(path),
            f"Target '{path}' resolves outside '{allowed_root}'.",
            "Keep all skill files inside the allowed root.",
        )


def _load_request_payload(request_arg: str) -> dict[str, Any]:
    """Load JSON payload from stdin ('-'), inline JSON ('{...}'), or a file path."""
    stripped = request_arg.lstrip()
    if request_arg == "-":
        raw = sys.stdin.read()
        source_label = "<stdin>"
    elif stripped.startswith("{"):
        raw = stripped
        source_label = "<inline-json>"
    else:
        req_path = Path(request_arg)
        source_label = str(req_path)
        if not req_path.exists():
            raise OpsError(
                "invalid_request_json",
                source_label,
                f"Request file '{source_label}' does not exist.",
                "Pass a valid JSON file path, '-' for stdin, or an inline JSON object '{...}'.",
            )
        if not req_path.is_file():
            raise OpsError(
                "invalid_request_json",
                source_label,
                f"Request path '{source_label}' is not a regular file.",
                "Pass a JSON file path, '-' for stdin, or inline JSON.",
            )
        try:
            raw = req_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise OpsError(
                "invalid_request_json",
                source_label,
                f"Could not read request file '{source_label}': {exc}",
                "Ensure the request file is readable UTF-8 JSON.",
            ) from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OpsError(
            "invalid_request_json",
            source_label,
            f"Invalid JSON in request ({source_label}): {exc.msg} (line {exc.lineno}, col {exc.colno}).",
            "Fix the JSON syntax or query --describe-schema for the expected payload shape.",
        ) from exc

    if not isinstance(data, dict):
        raise OpsError(
            "invalid_payload",
            source_label,
            f"Request payload must be a JSON object, got {type(data).__name__}.",
            "Wrap fields in a JSON object '{...}'.",
        )
    return data


def _format_yaml_scalar(value: Any, *, force_quote_str: bool = False) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    if not isinstance(value, str):
        raise OpsError(
            "invalid_payload",
            "<yaml>",
            f"Unsupported YAML scalar type: {type(value).__name__}.",
            "Use strings, booleans, numbers, lists, or string-to-string mappings.",
        )
    if "\n" in value or "\r" in value:
        return json.dumps(value, ensure_ascii=False)
    if force_quote_str:
        return json.dumps(value, ensure_ascii=False)
    lower = value.lower()
    if (
        lower in _YAML_SPECIAL_SCALARS
        or _YAML_NUMBER_RE.match(value)
        or value != value.strip()
        or not _YAML_SAFE_BARE_RE.match(value)
    ):
        return json.dumps(value, ensure_ascii=False)
    return value


def _format_frontmatter_value(key: str, value: Any) -> list[str]:
    if isinstance(value, dict):
        if not value:
            return [f"{key}: {{}}"]
        lines = [f"{key}:"]
        for sub_k, sub_v in value.items():
            lines.append(f"  {_format_yaml_scalar(str(sub_k))}: {_format_yaml_scalar(sub_v, force_quote_str=True)}")
        return lines
    if isinstance(value, list):
        if not value:
            return [f"{key}: []"]
        lines = [f"{key}:"]
        for item in value:
            lines.append(f"  - {_format_yaml_scalar(item)}")
        return lines
    if key == "description" and isinstance(value, str):
        # Keep simple plain description readable unless it needs quoting for YAML safety
        needs_quote = (
            "\n" in value
            or "\r" in value
            or value != value.strip()
            or ": " in value
            or value.endswith(":")
            or " #" in value
            or value.startswith(("#", "-", "?", "*", "&", "!", "|", ">", "'", '"', "%", "@", "`", "[", "{"))
            or value.lower() in _YAML_SPECIAL_SCALARS
            or bool(_YAML_NUMBER_RE.match(value))
        )
        rendered = json.dumps(value, ensure_ascii=False) if needs_quote else value
        return [f"{key}: {rendered}"]
    return [f"{key}: {_format_yaml_scalar(value)}"]


def render_frontmatter(fm_data: dict[str, Any]) -> str:
    """Serialize SKILL.md YAML frontmatter deterministically."""
    preferred_order = (
        list(lint_mod.PORTABLE_REQUIRED_FIELDS)
        + list(lint_mod.PORTABLE_OPTIONAL_FIELDS)
        + [f for f in lint_mod.ANTHROPIC_FRONTMATTER_FIELDS if f not in lint_mod.PORTABLE_ALL_FIELDS]
    )
    ordered_keys = [k for k in preferred_order if k in fm_data]
    remaining_keys = sorted(k for k in fm_data if k not in ordered_keys)

    lines = ["---"]
    for key in ordered_keys + remaining_keys:
        lines.extend(_format_frontmatter_value(key, fm_data[key]))
    lines.append("---")
    return "\n".join(lines) + "\n"


def render_openai_yaml(openai_data: dict[str, Any]) -> str:
    """Serialize agents/openai.yaml deterministically."""
    lines: list[str] = []
    interface = openai_data.get("interface")
    if isinstance(interface, dict):
        lines.append("interface:")
        iface_order = (
            list(lint_mod.OPENAI_REQUIRED_INTERFACE_FIELDS)
            + list(lint_mod.OPENAI_OPTIONAL_INTERFACE_FIELDS)
        )
        keys = [k for k in iface_order if k in interface] + sorted(
            k for k in interface if k not in iface_order
        )
        for key in keys:
            val = interface[key]
            lines.append(f"  {key}: {_format_yaml_scalar(val, force_quote_str=True)}")

    policy = openai_data.get("policy")
    if isinstance(policy, dict):
        if lines:
            lines.append("")
        lines.append("policy:")
        policy_order = list(lint_mod.OPENAI_POLICY_FIELDS)
        keys = [k for k in policy_order if k in policy] + sorted(
            k for k in policy if k not in policy_order
        )
        for key in keys:
            val = policy[key]
            if isinstance(val, list):
                if not val:
                    lines.append(f"  {key}: []")
                else:
                    lines.append(f"  {key}:")
                    for item in val:
                        lines.append(f"    - {_format_yaml_scalar(item)}")
            else:
                lines.append(f"  {key}: {_format_yaml_scalar(val)}")

    for extra_key in sorted(k for k in openai_data if k not in ("interface", "policy")):
        if lines:
            lines.append("")
        val = openai_data[extra_key]
        if isinstance(val, dict):
            lines.append(f"{extra_key}:")
            for sub_k, sub_v in val.items():
                lines.append(f"  {sub_k}: {_format_yaml_scalar(sub_v)}")
        else:
            lines.append(f"{extra_key}: {_format_yaml_scalar(val)}")

    return "\n".join(lines) + "\n"


def _apply_posture_parity(
    fm_data: dict[str, Any],
    openai_data: dict[str, Any] | None,
    *,
    requested_posture: str | None,
    requested_side_effects: list[str] | None,
    explicit_dmi_in_request: bool,
    explicit_allow_in_request: bool,
    skill_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Synchronize cross-host invocation posture across SKILL.md and agents/openai.yaml."""
    fm = dict(fm_data)
    oa = None if openai_data is None else {
        k: (dict(v) if isinstance(v, dict) else v) for k, v in openai_data.items()
    }

    if requested_side_effects is not None:
        if not isinstance(requested_side_effects, list) or not all(
            isinstance(x, str) and x.strip() for x in requested_side_effects
        ):
            raise OpsError(
                "invalid_payload",
                str(skill_dir),
                "side_effects must be a list of non-empty strings.",
                "Pass a JSON array of non-empty side-effect strings (or [] for none).",
            )
        if oa is not None:
            policy = dict(oa.get("policy") or {})
            policy["side_effects"] = list(requested_side_effects)
            oa["policy"] = policy

    posture: str | None = requested_posture
    if posture is None and oa is not None:
        pol = oa.get("policy")
        if isinstance(pol, dict) and isinstance(pol.get("invocation_posture"), str):
            posture = pol["invocation_posture"]

    if posture is not None:
        if posture not in POSTURE_PARITY_RULES:
            raise OpsError(
                "invalid_payload",
                str(skill_dir),
                f"Invalid invocation_posture {posture!r}.",
                f"Choose one of: {', '.join(POSTURE_PARITY_RULES.keys())}.",
                details={"allowed": list(POSTURE_PARITY_RULES.keys()), "received": posture},
            )
        rule = POSTURE_PARITY_RULES[posture]
        expected_allow = rule["allow_implicit_invocation"]
        expected_dmi = rule["disable_model_invocation"]

        if explicit_dmi_in_request and bool(fm.get("disable-model-invocation")) != expected_dmi:
            raise OpsError(
                "posture_parity_conflict",
                str(skill_dir / "SKILL.md"),
                (
                    f"invocation_posture='{posture}' requires disable-model-invocation="
                    f"{str(expected_dmi).lower()}, but request set "
                    f"disable-model-invocation={fm.get('disable-model-invocation')!r}."
                ),
                "Remove the conflicting override or change invocation_posture to match.",
            )

        if oa is not None:
            policy = dict(oa.get("policy") or {})
            if explicit_allow_in_request and policy.get("allow_implicit_invocation") != expected_allow:
                raise OpsError(
                    "posture_parity_conflict",
                    str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
                    (
                        f"invocation_posture='{posture}' requires allow_implicit_invocation="
                        f"{str(expected_allow).lower()}, but request set "
                        f"allow_implicit_invocation={policy.get('allow_implicit_invocation')!r}."
                    ),
                    "Remove the conflicting allow_implicit_invocation override or change invocation_posture.",
                )
            side_effects = policy.get("side_effects", [])
            if isinstance(side_effects, list) and side_effects and not rule["allow_side_effects"]:
                raise OpsError(
                    "posture_parity_conflict",
                    str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
                    f"invocation_posture='implicit' cannot declare non-empty side_effects ({side_effects}).",
                    "Use invocation_posture 'selective_implicit' or 'explicit_only', or clear side_effects.",
                )
            policy["invocation_posture"] = posture
            policy["allow_implicit_invocation"] = expected_allow
            if "side_effects" not in policy:
                policy["side_effects"] = []
            oa["policy"] = policy

        if expected_dmi:
            fm["disable-model-invocation"] = True
        else:
            fm.pop("disable-model-invocation", None)
    elif oa is not None and fm.get("disable-model-invocation") is True:
        policy = dict(oa.get("policy") or {})
        if policy.get("allow_implicit_invocation") is True:
            raise OpsError(
                "posture_parity_conflict",
                str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
                "SKILL.md sets disable-model-invocation: true while agents/openai.yaml sets allow_implicit_invocation: true.",
                "Set invocation_posture: 'explicit_only' (or remove disable-model-invocation) so both hosts agree.",
            )

    return fm, oa


def _validate_rendered_metadata(
    *,
    skill_dir: Path,
    dir_name: str,
    host: str,
    skill_md_text: str,
    openai_text: str | None,
) -> list[dict[str, Any]]:
    """Validate serialized SKILL.md frontmatter and agents/openai.yaml via lint_skill's live rules."""
    findings: list[dict[str, Any]] = []
    fm_text, _body_text, fm_start = lint_mod._extract_frontmatter(skill_md_text)
    if fm_text is None:
        raise OpsError(
            "validation_failed",
            str(skill_dir / "SKILL.md"),
            "Rendered SKILL.md is missing valid YAML frontmatter delimiters.",
            "Check frontmatter fields and retry.",
        )
    try:
        fm_data, fm_lines = lint_mod.parse_yaml(fm_text, start_line=fm_start)
    except lint_mod.YamlParseError as exc:
        raise OpsError(
            "validation_failed",
            str(skill_dir / "SKILL.md"),
            f"Rendered SKILL.md frontmatter failed YAML parsing: {exc.message} (line {exc.line}).",
            "Check string values in request payload.",
        ) from exc

    lint_mod._validate_portable_frontmatter(fm_data, fm_lines, dir_name, host, findings)

    openai_data: dict[str, Any] | None = None
    openai_lines: dict[str, int] = {}
    openai_exists = openai_text is not None
    if openai_text is not None:
        try:
            openai_data, openai_lines = lint_mod.parse_yaml(openai_text, start_line=1)
        except lint_mod.YamlParseError as exc:
            raise OpsError(
                "validation_failed",
                str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
                f"Rendered agents/openai.yaml failed YAML parsing: {exc.message} (line {exc.line}).",
                "Check openai fields in request payload.",
            ) from exc

    check_anthropic = host in ("anthropic", "all")
    check_openai = host in ("openai", "all")
    if check_anthropic:
        lint_mod._validate_anthropic(fm_data, fm_lines, openai_data, openai_lines, findings)
    if check_openai:
        lint_mod._validate_openai(
            fm_data,
            fm_lines,
            openai_data,
            openai_lines,
            openai_exists,
            findings,
            already_checked_cross_posture=check_anthropic,
        )
    return findings


def _atomic_write_text(path: Path, text: str) -> None:
    """Write UTF-8 text atomically via a temporary sibling file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(path.parent),
            prefix=f".{path.name}.skill-ops-",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        tmp_name = None
    except OSError as exc:
        raise OpsError(
            "io_error",
            str(path),
            f"Atomic write failed for '{path}': {exc}",
            "Check directory permissions and free disk space.",
        ) from exc
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _lint_summary(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": report["ok"],
        "exit_code": report["exit_code"],
        "errors": report["summary"]["errors"],
        "warnings": report["summary"]["warnings"],
        "findings": report["findings"],
    }


def cmd_inspect(skill_dir_arg: str, host: str, root_arg: str | None) -> dict[str, Any]:
    skill_dir, allowed_root = _resolve_root_and_skill_dir(skill_dir_arg, root_arg, must_exist=True)
    skill_md_path = skill_dir / "SKILL.md"
    openai_path = skill_dir / lint_mod.OPENAI_METADATA_RELPATH

    _check_regular_contained(skill_md_path, allowed_root, allow_missing=False)
    _check_regular_contained(openai_path, allowed_root, allow_missing=True)

    skill_text = skill_md_path.read_text(encoding="utf-8")
    fm_text, _body, fm_start = lint_mod._extract_frontmatter(skill_text)
    fm_data = lint_mod.parse_yaml(fm_text, start_line=fm_start)[0] if fm_text is not None else None

    openai_data: dict[str, Any] | None = None
    openai_digest: str | None = None
    if openai_path.exists():
        openai_text = openai_path.read_text(encoding="utf-8")
        openai_digest = _sha256_text(openai_text)
        try:
            openai_data = lint_mod.parse_yaml(openai_text, start_line=1)[0]
        except lint_mod.YamlParseError:
            openai_data = None

    lint_report = lint_mod.lint_skill(skill_dir, host=host)
    return {
        "ok": True,
        "operation": "inspect",
        "dry_run": True,
        "host": host,
        "skill_dir": str(skill_dir),
        "changed_paths": [],
        "digests": {
            "SKILL.md": _sha256_text(skill_text),
            lint_mod.OPENAI_METADATA_RELPATH: openai_digest,
        },
        "frontmatter": fm_data,
        "openai": openai_data,
        "lint": _lint_summary(lint_report),
    }


def cmd_init(
    skill_dir_arg: str,
    request_arg: str,
    host: str,
    root_arg: str | None,
    dry_run: bool,
) -> dict[str, Any]:
    skill_dir, allowed_root = _resolve_root_and_skill_dir(skill_dir_arg, root_arg, must_exist=False)
    payload = _load_request_payload(request_arg)

    skill_md_path = skill_dir / "SKILL.md"
    openai_path = skill_dir / lint_mod.OPENAI_METADATA_RELPATH
    if skill_md_path.exists() or skill_md_path.is_symlink():
        raise OpsError(
            "target_already_exists",
            str(skill_md_path),
            f"Target '{skill_md_path}' already exists.",
            "Use 'upsert-metadata' to update an existing skill or pick a new directory.",
        )
    if openai_path.exists() or openai_path.is_symlink():
        raise OpsError(
            "target_already_exists",
            str(openai_path),
            f"Target '{openai_path}' already exists.",
            "Use 'upsert-metadata' to update an existing skill or pick a new directory.",
        )

    dir_name = skill_dir.name
    name = payload.get("name", dir_name)
    description = payload.get("description")
    if not isinstance(name, str) or not name.strip():
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            "'name' must be a non-empty string.",
            "Omit 'name' to default to the directory name or pass a valid slug matching it.",
        )
    if not isinstance(description, str) or not description.strip():
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            "Required field 'description' must be a non-empty string.",
            "Provide a clear description stating what the skill does and when it triggers.",
        )

    extra_fm = payload.get("frontmatter", {})
    if not isinstance(extra_fm, dict):
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            "'frontmatter' must be a JSON object when provided.",
            "Pass a JSON object of additional frontmatter keys.",
        )
    fm_data: dict[str, Any] = {"name": name, "description": description}
    fm_data.update(extra_fm)
    fm_data["name"] = name
    fm_data["description"] = description

    body = payload.get("body")
    if body is None:
        title = " ".join(part.capitalize() for part in dir_name.split("-"))
        body = f"# {title}\n\n"
    elif not isinstance(body, str):
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            "'body' must be a string when provided.",
            "Provide Markdown body text as a string.",
        )
    if body and not body.endswith("\n"):
        body += "\n"

    openai_payload = payload.get("openai")
    include_openai = openai_payload is not None or host in ("openai", "all")
    openai_data: dict[str, Any] | None = None
    if include_openai:
        if openai_payload is not None and not isinstance(openai_payload, dict):
            raise OpsError(
                "invalid_payload",
                str(openai_path),
                "'openai' must be a JSON object when provided.",
                "Provide {'interface': {...}, 'policy': {...}} matching --describe-schema.",
            )
        openai_data = dict(openai_payload or {})
        if "policy" not in openai_data:
            openai_data["policy"] = {
                "allow_implicit_invocation": True,
                "invocation_posture": "implicit",
                "side_effects": [],
            }

    requested_posture = payload.get("invocation_posture")
    if requested_posture is None and isinstance(openai_data, dict):
        pol = openai_data.get("policy")
        if isinstance(pol, dict):
            requested_posture = pol.get("invocation_posture")
    requested_side_effects = payload.get("side_effects")
    explicit_dmi = "disable-model-invocation" in extra_fm
    explicit_allow = (
        isinstance(openai_payload, dict)
        and isinstance(openai_payload.get("policy"), dict)
        and "allow_implicit_invocation" in openai_payload["policy"]
    )

    fm_data, openai_data = _apply_posture_parity(
        fm_data,
        openai_data,
        requested_posture=requested_posture,
        requested_side_effects=requested_side_effects,
        explicit_dmi_in_request=explicit_dmi,
        explicit_allow_in_request=explicit_allow,
        skill_dir=skill_dir,
    )

    skill_md_text = render_frontmatter(fm_data) + body
    openai_text = render_openai_yaml(openai_data) if openai_data is not None else None

    # Pre-commit full lint inside an isolated staging directory
    with tempfile.TemporaryDirectory(prefix="skill-ops-stage-") as stage_root:
        staged_skill = Path(stage_root) / dir_name
        staged_skill.mkdir(parents=True, exist_ok=True)
        (staged_skill / "SKILL.md").write_text(skill_md_text, encoding="utf-8")
        if openai_text is not None:
            (staged_skill / "agents").mkdir(parents=True, exist_ok=True)
            (staged_skill / lint_mod.OPENAI_METADATA_RELPATH).write_text(openai_text, encoding="utf-8")
        stage_report = lint_mod.lint_skill(staged_skill, host=host)

    if not stage_report["ok"]:
        raise OpsError(
            "validation_failed",
            str(skill_dir),
            f"Staged skill failed lint validation with {stage_report['summary']['errors']} error(s).",
            "Fix the reported lint findings in the request payload and retry.",
            details={"findings": stage_report["findings"]},
        )

    changed_paths = ["SKILL.md"]
    if openai_text is not None:
        changed_paths.append(lint_mod.OPENAI_METADATA_RELPATH)

    if not dry_run:
        _check_regular_contained(skill_md_path, allowed_root, allow_missing=True)
        _atomic_write_text(skill_md_path, skill_md_text)
        if openai_text is not None:
            _check_regular_contained(openai_path, allowed_root, allow_missing=True)
            _atomic_write_text(openai_path, openai_text)
        final_report = lint_mod.lint_skill(skill_dir, host=host)
    else:
        final_report = stage_report

    return {
        "ok": True,
        "operation": "init",
        "dry_run": dry_run,
        "host": host,
        "skill_dir": str(skill_dir),
        "changed_paths": changed_paths,
        "digests": {
            "SKILL.md": _sha256_text(skill_md_text),
            lint_mod.OPENAI_METADATA_RELPATH: _sha256_text(openai_text) if openai_text is not None else None,
        },
        "lint": _lint_summary(final_report),
    }


def cmd_upsert_metadata(
    skill_dir_arg: str,
    request_arg: str,
    host: str,
    root_arg: str | None,
    dry_run: bool,
) -> dict[str, Any]:
    skill_dir, allowed_root = _resolve_root_and_skill_dir(skill_dir_arg, root_arg, must_exist=True)
    payload = _load_request_payload(request_arg)

    skill_md_path = skill_dir / "SKILL.md"
    openai_path = skill_dir / lint_mod.OPENAI_METADATA_RELPATH
    _check_regular_contained(skill_md_path, allowed_root, allow_missing=False)
    _check_regular_contained(openai_path, allowed_root, allow_missing=True)

    orig_skill_text = skill_md_path.read_text(encoding="utf-8")
    orig_skill_digest = _sha256_text(orig_skill_text)
    orig_openai_text = openai_path.read_text(encoding="utf-8") if openai_path.exists() else None
    orig_openai_digest = _sha256_text(orig_openai_text) if orig_openai_text is not None else None

    # Optimistic concurrency check
    expected_digests = payload.get("expected_digests")
    if expected_digests is not None:
        if not isinstance(expected_digests, dict):
            raise OpsError(
                "invalid_payload",
                str(skill_dir),
                "'expected_digests' must be a JSON object mapping relative paths to SHA-256 hex strings or null.",
                "Run 'skill_ops.py inspect <skill-dir>' to capture current digests.",
            )
        current_map = {
            "SKILL.md": orig_skill_digest,
            lint_mod.OPENAI_METADATA_RELPATH: orig_openai_digest,
        }
        for rel_key, expected_val in expected_digests.items():
            if rel_key not in current_map:
                raise OpsError(
                    "invalid_payload",
                    str(skill_dir),
                    f"Unsupported key in expected_digests: {rel_key!r}.",
                    f"Allowed keys: {', '.join(current_map.keys())}.",
                )
            actual_val = current_map[rel_key]
            if actual_val != expected_val:
                raise OpsError(
                    "conflict_digest_mismatch",
                    str(skill_dir / rel_key),
                    f"Digest mismatch for '{rel_key}': expected {expected_val!r}, found {actual_val!r}.",
                    "Re-read the Canonical Source with 'inspect', reconcile changes, and retry with fresh expected_digests.",
                    details={"file": rel_key, "expected": expected_val, "actual": actual_val},
                )

    fm_text, body_text, fm_start = lint_mod._extract_frontmatter(orig_skill_text)
    if fm_text is None:
        raise OpsError(
            "validation_failed",
            str(skill_md_path),
            "Existing SKILL.md does not have valid YAML frontmatter.",
            "Repair SKILL.md frontmatter before running upsert-metadata.",
        )
    try:
        fm_data, _ = lint_mod.parse_yaml(fm_text, start_line=fm_start)
    except lint_mod.YamlParseError as exc:
        raise OpsError(
            "validation_failed",
            str(skill_md_path),
            f"Existing SKILL.md frontmatter failed YAML parsing: {exc.message} (line {exc.line}).",
            "Fix YAML syntax in SKILL.md before running upsert-metadata.",
        ) from exc

    fm_patch = payload.get("frontmatter", {})
    if not isinstance(fm_patch, dict):
        raise OpsError(
            "invalid_payload",
            str(skill_md_path),
            "'frontmatter' must be a JSON object when provided.",
            "Pass a JSON object of frontmatter fields to set.",
        )
    unset_fm = payload.get("unset_frontmatter", [])
    if not isinstance(unset_fm, list) or not all(isinstance(k, str) for k in unset_fm):
        raise OpsError(
            "invalid_payload",
            str(skill_md_path),
            "'unset_frontmatter' must be a list of field-name strings.",
            "Pass a JSON array of frontmatter key names to remove.",
        )

    new_fm = dict(fm_data)
    for key in unset_fm:
        new_fm.pop(key, None)
    new_fm.update(fm_patch)

    orig_openai_data: dict[str, Any] | None = None
    if orig_openai_text is not None:
        try:
            orig_openai_data, _ = lint_mod.parse_yaml(orig_openai_text, start_line=1)
        except lint_mod.YamlParseError as exc:
            raise OpsError(
                "validation_failed",
                str(openai_path),
                f"Existing agents/openai.yaml failed YAML parsing: {exc.message} (line {exc.line}).",
                "Fix YAML syntax in agents/openai.yaml before running upsert-metadata.",
            ) from exc

    openai_patch = payload.get("openai")
    if openai_patch is not None and not isinstance(openai_patch, dict):
        raise OpsError(
            "invalid_payload",
            str(openai_path),
            "'openai' must be a JSON object when provided.",
            "Pass {'interface': {...}, 'policy': {...}} to update agents/openai.yaml.",
        )

    new_openai: dict[str, Any] | None = None
    if orig_openai_data is not None or openai_patch is not None:
        new_openai = {
            k: (dict(v) if isinstance(v, dict) else v)
            for k, v in (orig_openai_data or {}).items()
        }
        if openai_patch is not None:
            for section, sec_val in openai_patch.items():
                if isinstance(sec_val, dict) and isinstance(new_openai.get(section), dict):
                    merged = dict(new_openai[section])
                    merged.update(sec_val)
                    new_openai[section] = merged
                else:
                    new_openai[section] = sec_val

    requested_posture = payload.get("invocation_posture")
    if requested_posture is None and isinstance(openai_patch, dict):
        pol_patch = openai_patch.get("policy")
        if isinstance(pol_patch, dict) and "invocation_posture" in pol_patch:
            requested_posture = pol_patch["invocation_posture"]
    requested_side_effects = payload.get("side_effects")
    explicit_dmi = "disable-model-invocation" in fm_patch
    explicit_allow = (
        isinstance(openai_patch, dict)
        and isinstance(openai_patch.get("policy"), dict)
        and "allow_implicit_invocation" in openai_patch["policy"]
    )

    new_fm, new_openai = _apply_posture_parity(
        new_fm,
        new_openai,
        requested_posture=requested_posture,
        requested_side_effects=requested_side_effects,
        explicit_dmi_in_request=explicit_dmi,
        explicit_allow_in_request=explicit_allow,
        skill_dir=skill_dir,
    )

    # Preserve exact original text when semantic data is unchanged (idempotent no-op)
    fm_changed = new_fm != fm_data
    openai_changed = new_openai != orig_openai_data

    candidate_skill_text = (render_frontmatter(new_fm) + body_text) if fm_changed else orig_skill_text
    candidate_openai_text = (
        render_openai_yaml(new_openai)
        if (openai_changed and new_openai is not None)
        else orig_openai_text
    )

    # Pre-commit validation of rendered metadata before touching disk
    meta_findings = _validate_rendered_metadata(
        skill_dir=skill_dir,
        dir_name=skill_dir.name,
        host=host,
        skill_md_text=candidate_skill_text,
        openai_text=candidate_openai_text,
    )
    meta_errors = [f for f in meta_findings if f["severity"] == "error"]
    if meta_errors:
        raise OpsError(
            "validation_failed",
            str(skill_dir),
            f"Candidate metadata failed lint validation with {len(meta_errors)} error(s).",
            "Fix the reported lint findings in the request payload and retry.",
            details={"findings": meta_findings},
        )

    changed_paths: list[str] = []
    if candidate_skill_text != orig_skill_text:
        changed_paths.append("SKILL.md")
    if candidate_openai_text != orig_openai_text:
        changed_paths.append(lint_mod.OPENAI_METADATA_RELPATH)

    if not dry_run and changed_paths:
        wrote_skill = False
        try:
            if "SKILL.md" in changed_paths:
                _atomic_write_text(skill_md_path, candidate_skill_text)
                wrote_skill = True
            if lint_mod.OPENAI_METADATA_RELPATH in changed_paths and candidate_openai_text is not None:
                _atomic_write_text(openai_path, candidate_openai_text)
        except Exception:
            if wrote_skill:
                try:
                    _atomic_write_text(skill_md_path, orig_skill_text)
                except Exception:
                    pass
            raise

    if dry_run:
        lint_info = {
            "ok": True,
            "exit_code": 0,
            "errors": 0,
            "warnings": sum(1 for f in meta_findings if f["severity"] == "warning"),
            "findings": meta_findings,
        }
    else:
        final_report = lint_mod.lint_skill(skill_dir, host=host)
        lint_info = _lint_summary(final_report)
        if not final_report["ok"]:
            raise OpsError(
                "validation_failed",
                str(skill_dir),
                f"Post-write lint failed with {final_report['summary']['errors']} error(s).",
                "Inspect findings and fix remaining skill issues.",
                details={"findings": final_report["findings"]},
            )

    return {
        "ok": True,
        "operation": "upsert-metadata",
        "dry_run": dry_run,
        "host": host,
        "skill_dir": str(skill_dir),
        "changed_paths": changed_paths,
        "digests": {
            "SKILL.md": _sha256_text(candidate_skill_text),
            lint_mod.OPENAI_METADATA_RELPATH: (
                _sha256_text(candidate_openai_text) if candidate_openai_text is not None else None
            ),
        },
        "lint": lint_info,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skill_ops.py",
        description="Inspect, scaffold, and deterministically update Agent Skill metadata.",
    )
    parser.add_argument(
        "--describe-schema",
        action="store_true",
        help="Print machine-readable write-mode JSON schema and exit 0.",
    )
    sub = parser.add_subparsers(dest="command")

    for name, help_text, needs_request, supports_dry_run in (
        ("inspect", "Read skill frontmatter, agents/openai.yaml, SHA-256 digests, and lint status.", False, False),
        ("init", "Scaffold a new skill directory with validated SKILL.md and optional agents/openai.yaml.", True, True),
        ("upsert-metadata", "Update SKILL.md frontmatter and/or agents/openai.yaml while preserving body.", True, True),
    ):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("skill_dir", help="Target skill directory path.")
        if needs_request:
            sp.add_argument(
                "--request",
                required=True,
                help="JSON request payload: file path, '-' for stdin, or inline JSON '{...}'.",
            )
        sp.add_argument(
            "--host",
            choices=lint_mod.VALID_HOSTS,
            default="all",
            help="Host validation scope (default: all).",
        )
        sp.add_argument(
            "--root",
            default=None,
            help="Explicit allowed root directory for path containment checks.",
        )
        if supports_dry_run:
            sp.add_argument(
                "--dry-run",
                action="store_true",
                help="Validate and compute receipt without writing files.",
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

    if not args.command:
        err = OpsError(
            "invalid_argument",
            "<cli>",
            "Missing subcommand (inspect, init, upsert-metadata) or --describe-schema.",
            "Run 'skill_ops.py --help' or 'skill_ops.py --describe-schema'.",
        )
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return err.exit_code

    try:
        if args.command == "inspect":
            result = cmd_inspect(args.skill_dir, args.host, args.root)
        elif args.command == "init":
            result = cmd_init(args.skill_dir, args.request, args.host, args.root, args.dry_run)
        elif args.command == "upsert-metadata":
            result = cmd_upsert_metadata(args.skill_dir, args.request, args.host, args.root, args.dry_run)
        else:
            raise OpsError(
                "invalid_argument",
                "<cli>",
                f"Unknown command: {args.command}",
                "Use inspect, init, or upsert-metadata.",
            )
    except OpsError as err:
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return err.exit_code

    print(json.dumps(result, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
