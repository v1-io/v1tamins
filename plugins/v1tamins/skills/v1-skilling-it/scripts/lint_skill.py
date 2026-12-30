#!/usr/bin/env python3
"""Stdlib-only Agent Skill validator and schema publisher.

Validates a skill directory against the portable Agent Skills protocol and
optional Anthropic and OpenAI host adapters.

Usage:
  lint_skill.py <skill-dir> [--host portable|anthropic|openai|all] [--json]
  lint_skill.py --describe-schema [portable|anthropic|openai|all]

Exit codes:
  0  Zero validation errors (warnings allowed)
  1  One or more validation errors
  2  CLI usage error, missing/unreadable skill directory, or escaping-root error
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
VALID_HOSTS = ("portable", "anthropic", "openai", "all")

EXIT_OK = 0
EXIT_VALIDATION_ERROR = 1
EXIT_USAGE_OR_ROOT_ERROR = 2

# Portable Agent Skills protocol constants
NAME_REGEX_STR = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
NAME_REGEX = re.compile(NAME_REGEX_STR)
NAME_MIN_LENGTH = 1
NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 1024
DESCRIPTION_ADVISORY_MAX_LENGTH = 180
COMPATIBILITY_MAX_LENGTH = 500
BODY_ADVISORY_MAX_LINES = 500

PORTABLE_REQUIRED_FIELDS = ("name", "description")
PORTABLE_OPTIONAL_FIELDS = ("license", "compatibility", "metadata", "allowed-tools")
PORTABLE_ALL_FIELDS = PORTABLE_REQUIRED_FIELDS + PORTABLE_OPTIONAL_FIELDS

# Anthropic host adapter constants
ANTHROPIC_FRONTMATTER_FIELDS = (
    "when_to_use",
    "argument-hint",
    "arguments",
    "disable-model-invocation",
    "user-invocable",
    "context",
    "agent",
    "allowed-tools",
    "disallowed-tools",
)
ANTHROPIC_BOOLEAN_FIELDS = ("disable-model-invocation", "user-invocable")
ANTHROPIC_CONTEXT_VALUES = ("fork",)
ANTHROPIC_STRING_FIELDS = ("when_to_use", "argument-hint", "agent")
ANTHROPIC_STRING_OR_LIST_FIELDS = ("arguments", "allowed-tools", "disallowed-tools")

# OpenAI host adapter constants
OPENAI_METADATA_RELPATH = "agents/openai.yaml"
OPENAI_REQUIRED_INTERFACE_FIELDS = ("display_name", "short_description", "default_prompt")
OPENAI_OPTIONAL_INTERFACE_FIELDS = ("icon_small", "icon_large", "brand_color")
OPENAI_INVOCATION_POSTURES = ("implicit", "selective_implicit", "explicit_only")
OPENAI_POLICY_FIELDS = ("allow_implicit_invocation", "products", "invocation_posture", "side_effects")

# Finding codes that trigger exit code 2 (escaping-root / path-containment breach)
ESCAPING_ROOT_CODES = frozenset({"link_escapes_root", "symlink_escapes_root"})

FINDING_CODES: dict[str, dict[str, str]] = {
    "missing_skill_dir_arg": {
        "severity": "error",
        "host": "portable",
        "summary": "Missing required positional <skill-dir> CLI argument.",
    },
    "skill_dir_not_found": {
        "severity": "error",
        "host": "portable",
        "summary": "Target skill directory does not exist.",
    },
    "skill_dir_not_directory": {
        "severity": "error",
        "host": "portable",
        "summary": "Target path is not a directory.",
    },
    "skill_dir_unreadable": {
        "severity": "error",
        "host": "portable",
        "summary": "Target skill directory is not readable.",
    },
    "missing_skill_md": {
        "severity": "error",
        "host": "portable",
        "summary": "Skill directory does not contain SKILL.md.",
    },
    "unreadable_file": {
        "severity": "error",
        "host": "portable",
        "summary": "Required file cannot be read as UTF-8 text.",
    },
    "symlink_escapes_root": {
        "severity": "error",
        "host": "portable",
        "summary": "Symlink resolves outside the allowed package root.",
    },
    "broken_symlink": {
        "severity": "error",
        "host": "portable",
        "summary": "Symlink target does not exist.",
    },
    "missing_frontmatter": {
        "severity": "error",
        "host": "portable",
        "summary": "SKILL.md is missing opening or closing YAML frontmatter delimiters.",
    },
    "invalid_frontmatter_yaml": {
        "severity": "error",
        "host": "portable",
        "summary": "SKILL.md YAML frontmatter failed to parse.",
    },
    "frontmatter_not_mapping": {
        "severity": "error",
        "host": "portable",
        "summary": "SKILL.md YAML frontmatter must be a key-value mapping.",
    },
    "missing_name": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter is missing required non-empty 'name'.",
    },
    "invalid_name_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'name' must be a string.",
    },
    "invalid_name_length": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'name' length is outside 1-64 characters.",
    },
    "invalid_name_format": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'name' does not match lowercase kebab-case regex.",
    },
    "name_dir_mismatch": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'name' does not match the parent directory name.",
    },
    "missing_description": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter is missing required non-empty 'description'.",
    },
    "invalid_description_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'description' must be a string.",
    },
    "description_too_long": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'description' exceeds 1024 characters.",
    },
    "description_advisory_length": {
        "severity": "warning",
        "host": "portable",
        "summary": "Frontmatter 'description' exceeds 180-character conciseness guidance.",
    },
    "invalid_compatibility_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'compatibility' must be a string.",
    },
    "compatibility_too_long": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'compatibility' exceeds 500 characters.",
    },
    "invalid_license_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'license' must be a string.",
    },
    "invalid_metadata_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'metadata' must be a mapping.",
    },
    "invalid_metadata_entry_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'metadata' entries must map strings to strings.",
    },
    "nonportable_allowed_tools": {
        "severity": "warning",
        "host": "portable",
        "summary": "List-valued 'allowed-tools' uses a Claude extension.",
    },
    "invalid_allowed_tools_type": {
        "severity": "error",
        "host": "portable",
        "summary": "Frontmatter 'allowed-tools' must be a non-empty string or list of non-empty strings.",
    },
    "unknown_frontmatter_field": {
        "severity": "warning",
        "host": "portable",
        "summary": "Frontmatter contains a field outside the active host schema.",
    },
    "body_exceeds_advisory_lines": {
        "severity": "warning",
        "host": "portable",
        "summary": "SKILL.md body exceeds the 500-line progressive-disclosure recommendation.",
    },
    "file_uri_link": {
        "severity": "error",
        "host": "portable",
        "summary": "Local markdown link uses a file: URI instead of a relative path.",
    },
    "link_escapes_root": {
        "severity": "error",
        "host": "portable",
        "summary": "Local markdown link traverses or points outside the allowed package root.",
    },
    "broken_local_link": {
        "severity": "error",
        "host": "portable",
        "summary": "Local markdown link target does not exist.",
    },
    "multi_hop_reference_chain": {
        "severity": "warning",
        "host": "portable",
        "summary": "Reference file links to another reference not linked directly from SKILL.md.",
    },
    "invalid_boolean_field": {
        "severity": "error",
        "host": "all",
        "summary": "Boolean frontmatter or policy field was not given a boolean value.",
    },
    "invalid_context_value": {
        "severity": "error",
        "host": "anthropic",
        "summary": "Frontmatter 'context' is not an allowed Anthropic value.",
    },
    "invalid_string_field": {
        "severity": "error",
        "host": "anthropic",
        "summary": "Anthropic string frontmatter field must be a non-empty string.",
    },
    "invalid_field_type": {
        "severity": "error",
        "host": "anthropic",
        "summary": "Anthropic frontmatter field has an invalid value type.",
    },
    "agent_without_fork_context": {
        "severity": "warning",
        "host": "anthropic",
        "summary": "Frontmatter sets 'agent' without 'context: fork'.",
    },
    "posture_conflict": {
        "severity": "error",
        "host": "all",
        "summary": "Invocation posture conflicts between SKILL.md and agents/openai.yaml.",
    },
    "missing_openai_metadata": {
        "severity": "warning",
        "host": "openai",
        "summary": "agents/openai.yaml is absent when validating with OpenAI host adapter.",
    },
    "invalid_openai_yaml": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml failed to parse as YAML.",
    },
    "openai_yaml_not_mapping": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml root must be a key-value mapping.",
    },
    "missing_openai_interface": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml is missing required 'interface' mapping.",
    },
    "invalid_openai_interface_type": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'interface' must be a mapping.",
    },
    "missing_openai_interface_field": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'interface' is missing a required non-empty string field.",
    },
    "invalid_openai_interface_field_type": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'interface' field must be a non-empty string.",
    },
    "invalid_openai_policy_type": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'policy' must be a mapping.",
    },
    "invalid_invocation_posture": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'policy.invocation_posture' is not an allowed value.",
    },
    "invalid_side_effects_type": {
        "severity": "error",
        "host": "openai",
        "summary": "agents/openai.yaml 'policy.side_effects' must be a list of non-empty strings.",
    },
    "unknown_openai_policy_field": {
        "severity": "warning",
        "host": "openai",
        "summary": "agents/openai.yaml 'policy' contains a field outside the OpenAI policy schema.",
    },
}


def describe_schema(scope: str = "all") -> dict[str, Any]:
    """Build machine-readable JSON schema directly from live module constants."""
    if scope not in VALID_HOSTS:
        raise ValueError(f"Unsupported schema scope: {scope!r}")

    schema: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "scope": scope,
        "valid_hosts": list(VALID_HOSTS),
        "exit_codes": {
            "ok": EXIT_OK,
            "validation_error": EXIT_VALIDATION_ERROR,
            "usage_or_root_error": EXIT_USAGE_OR_ROOT_ERROR,
        },
        "escaping_root_codes": sorted(ESCAPING_ROOT_CODES),
    }

    if scope in ("portable", "all"):
        schema["portable"] = {
            "required_files": ["SKILL.md"],
            "name": {
                "required": True,
                "min_length": NAME_MIN_LENGTH,
                "max_length": NAME_MAX_LENGTH,
                "regex": NAME_REGEX_STR,
                "must_match_parent_dir": True,
            },
            "description": {
                "required": True,
                "non_empty": True,
                "max_length": DESCRIPTION_MAX_LENGTH,
                "advisory_max_length": DESCRIPTION_ADVISORY_MAX_LENGTH,
            },
            "compatibility": {
                "required": False,
                "max_length": COMPATIBILITY_MAX_LENGTH,
            },
            "metadata": {
                "required": False,
                "key_type": "string",
                "value_type": "string",
            },
            "frontmatter_fields": {
                "required": list(PORTABLE_REQUIRED_FIELDS),
                "optional": list(PORTABLE_OPTIONAL_FIELDS),
            },
            "allowed-tools": {"experimental": True, "portable_type": "space-delimited string"},
            "body_advisory_max_lines": BODY_ADVISORY_MAX_LINES,
            "link_containment": {
                "allowed_root": "plugin_package_root_if_in_plugin_else_skill_dir",
                "forbid_file_uri": True,
                "forbid_escaping_symlinks": True,
                "forbid_escaping_traversal": True,
                "warn_multi_hop_references": True,
            },
        }

    if scope in ("anthropic", "all"):
        schema["anthropic"] = {
            "frontmatter_fields": list(ANTHROPIC_FRONTMATTER_FIELDS),
            "boolean_fields": list(ANTHROPIC_BOOLEAN_FIELDS),
            "context_values": list(ANTHROPIC_CONTEXT_VALUES),
            "string_fields": list(ANTHROPIC_STRING_FIELDS),
            "string_or_list_fields": list(ANTHROPIC_STRING_OR_LIST_FIELDS),
            "cross_host_parity": {
                "disable_model_invocation_true_forbids_openai_allow_implicit_true": True,
            },
        }

    if scope in ("openai", "all"):
        schema["openai"] = {
            "metadata_file": OPENAI_METADATA_RELPATH,
            "accepted_skill_md_fields": ["disable-model-invocation"],
            "interface": {
                "required_only_with": "v1tamins policy.invocation_posture",
                "required_non_empty_strings": list(OPENAI_REQUIRED_INTERFACE_FIELDS),
                "optional_strings": list(OPENAI_OPTIONAL_INTERFACE_FIELDS),
            },
            "policy": {
                "fields": list(OPENAI_POLICY_FIELDS),
                "v1tamins_extensions": ["invocation_posture", "side_effects"],
                "allow_implicit_invocation_type": "boolean",
                "invocation_posture_values": list(OPENAI_INVOCATION_POSTURES),
                "side_effects_type": "list[string]",
                "parity": {
                    "explicit_only": {
                        "allow_implicit_invocation": False,
                        "skill_md_disable_model_invocation": True,
                    },
                    "selective_implicit": {
                        "allow_implicit_invocation": True,
                        "skill_md_disable_model_invocation": False,
                    },
                    "implicit": {
                        "allow_implicit_invocation_not_false": True,
                        "skill_md_disable_model_invocation": False,
                    },
                },
            },
        }

    allowed_code_hosts = {"portable"} if scope == "portable" else (
        {"portable", scope, "all"} if scope in ("anthropic", "openai") else set(VALID_HOSTS)
    )
    schema["finding_codes"] = {
        code: meta
        for code, meta in FINDING_CODES.items()
        if meta["host"] in allowed_code_hosts
    }
    return schema


# ---------------------------------------------------------------------------
# Minimal stdlib-only YAML subset parser (handles frontmatter & openai.yaml)
# ---------------------------------------------------------------------------

class YamlParseError(Exception):
    """Raised when YAML frontmatter or openai.yaml cannot be parsed cleanly."""

    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


def _strip_comment(raw: str) -> str:
    """Strip an unquoted `# ...` comment from a YAML line."""
    in_single = False
    in_double = False
    escaped = False
    idx = 0
    n = len(raw)
    while idx < n:
        ch = raw[idx]
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                if idx + 1 < n and raw[idx + 1] == "'":
                    idx += 2
                    continue
                in_single = False
        else:
            at_token_start = idx == 0 or raw[idx - 1].isspace() or raw[idx - 1] in ":,[{"
            if ch == '"' and at_token_start:
                in_double = True
            elif ch == "'" and at_token_start:
                in_single = True
            elif ch == "#" and (idx == 0 or raw[idx - 1].isspace()):
                return raw[:idx].rstrip()
        idx += 1
    return raw.rstrip()


def _split_top_level(text: str, sep: str, line_no: int) -> list[str]:
    """Split flow collection text by sep, respecting quotes and nested brackets."""
    parts: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    depth_sq = 0
    depth_cu = 0
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if in_double:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            idx += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'":
                if idx + 1 < n and text[idx + 1] == "'":
                    buf.append("'")
                    idx += 2
                    continue
                in_single = False
            idx += 1
            continue
        at_token_start = not buf or buf[-1].isspace() or buf[-1] in ":,[{"
        if ch == '"' and at_token_start:
            in_double = True
            buf.append(ch)
        elif ch == "'" and at_token_start:
            in_single = True
            buf.append(ch)
        elif ch == "[":
            depth_sq += 1
            buf.append(ch)
        elif ch == "]":
            depth_sq -= 1
            if depth_sq < 0:
                raise YamlParseError("Unmatched closing ']'", line_no)
            buf.append(ch)
        elif ch == "{":
            depth_cu += 1
            buf.append(ch)
        elif ch == "}":
            depth_cu -= 1
            if depth_cu < 0:
                raise YamlParseError("Unmatched closing '}'", line_no)
            buf.append(ch)
        elif ch == sep and depth_sq == 0 and depth_cu == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        idx += 1
    if in_single or in_double:
        raise YamlParseError("Unterminated quoted string", line_no)
    if depth_sq != 0 or depth_cu != 0:
        raise YamlParseError("Unclosed flow collection", line_no)
    tail = "".join(buf).strip()
    if tail or parts:
        if tail:
            parts.append(tail)
    return parts


def _find_key_colon(text: str, line_no: int) -> int:
    """Return index of key-value separator ':' for a mapping entry, or -1."""
    if not text or text[0] in ("[", "{"):
        return -1
    if text[0] == '"':
        escaped = False
        for idx in range(1, len(text)):
            ch = text[idx]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                rest_idx = idx + 1
                while rest_idx < len(text) and text[rest_idx].isspace():
                    rest_idx += 1
                if rest_idx < len(text) and text[rest_idx] == ":":
                    after = rest_idx + 1
                    if after == len(text) or text[after].isspace():
                        return rest_idx
                return -1
        raise YamlParseError("Unterminated quoted string", line_no)
    if text[0] == "'":
        idx = 1
        n = len(text)
        while idx < n:
            if text[idx] == "'":
                if idx + 1 < n and text[idx + 1] == "'":
                    idx += 2
                    continue
                rest_idx = idx + 1
                while rest_idx < n and text[rest_idx].isspace():
                    rest_idx += 1
                if rest_idx < n and text[rest_idx] == ":":
                    after = rest_idx + 1
                    if after == n or text[after].isspace():
                        return rest_idx
                return -1
            idx += 1
        raise YamlParseError("Unterminated quoted string", line_no)

    for idx, ch in enumerate(text):
        if ch == ":":
            next_idx = idx + 1
            if next_idx == len(text) or text[next_idx].isspace():
                return idx
    return -1


def _parse_double_quoted(raw: str, line_no: int) -> str:
    if len(raw) < 2 or not raw.endswith('"'):
        raise YamlParseError("Unterminated double-quoted string", line_no)
    inner = raw[1:-1]
    out: list[str] = []
    idx = 0
    while idx < len(inner):
        ch = inner[idx]
        if ch == "\\":
            if idx + 1 >= len(inner):
                raise YamlParseError("Dangling escape in double-quoted string", line_no)
            nxt = inner[idx + 1]
            escapes = {
                "0": "\0",
                "a": "\a",
                "b": "\b",
                "t": "\t",
                "n": "\n",
                "v": "\v",
                "f": "\f",
                "r": "\r",
                "e": "\x1b",
                " ": " ",
                '"': '"',
                "\\": "\\",
                "/": "/",
                "'": "'",
                "N": "\x85",
                "_": "\xa0",
                "L": "\u2028",
                "P": "\u2029",
            }
            if nxt in escapes:
                out.append(escapes[nxt])
                idx += 2
            elif nxt == "x":
                if idx + 3 >= len(inner):
                    raise YamlParseError("Truncated \\x escape in string", line_no)
                hex_part = inner[idx + 2 : idx + 4]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise YamlParseError("Invalid \\x escape in string", line_no) from exc
                idx += 4
            elif nxt == "u":
                if idx + 5 >= len(inner):
                    raise YamlParseError("Truncated \\u escape in string", line_no)
                hex_part = inner[idx + 2 : idx + 6]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise YamlParseError("Invalid unicode escape in string", line_no) from exc
                idx += 6
            elif nxt == "U":
                if idx + 9 >= len(inner):
                    raise YamlParseError("Truncated \\U escape in string", line_no)
                hex_part = inner[idx + 2 : idx + 10]
                try:
                    codepoint = int(hex_part, 16)
                    if codepoint > 0x10FFFF:
                        raise ValueError("out of range")
                    out.append(chr(codepoint))
                except ValueError as exc:
                    raise YamlParseError("Invalid \\U unicode escape in string", line_no) from exc
                idx += 10
            else:
                raise YamlParseError(f"Unsupported escape '\\{nxt}' in double-quoted string", line_no)
        else:
            if ch == '"':
                raise YamlParseError("Unescaped quote inside double-quoted string", line_no)
            out.append(ch)
            idx += 1
    return "".join(out)


def _parse_single_quoted(raw: str, line_no: int) -> str:
    if len(raw) < 2 or not raw.endswith("'"):
        raise YamlParseError("Unterminated single-quoted string", line_no)
    inner = raw[1:-1]
    out: list[str] = []
    idx = 0
    while idx < len(inner):
        if inner[idx] == "'":
            if idx + 1 < len(inner) and inner[idx + 1] == "'":
                out.append("'")
                idx += 2
            else:
                raise YamlParseError("Unescaped single quote inside single-quoted string", line_no)
        else:
            out.append(inner[idx])
            idx += 1
    return "".join(out)


def _parse_scalar(raw: str, line_no: int) -> Any:
    val = raw.strip()
    if val == "":
        return None
    if val.startswith('"'):
        return _parse_double_quoted(val, line_no)
    if val.startswith("'"):
        return _parse_single_quoted(val, line_no)
    if val.startswith("["):
        if not val.endswith("]"):
            raise YamlParseError("Unclosed inline list '['", line_no)
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item, line_no) for item in _split_top_level(inner, ",", line_no)]
    if val.startswith("{"):
        if not val.endswith("}"):
            raise YamlParseError("Unclosed inline mapping '{'", line_no)
        inner = val[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for entry in _split_top_level(inner, ",", line_no):
            colon = _find_key_colon(entry, line_no)
            if colon < 0:
                raise YamlParseError("Invalid entry in inline mapping", line_no)
            key = _parse_key(entry[:colon].strip(), line_no)
            result[key] = _parse_scalar(entry[colon + 1 :].strip(), line_no)
        return result

    if re.search(r":(?:\s|$)", val) or re.match(r"[`@%*&!|>,\]}#]|[-?](?:\s|$)", val):
        raise YamlParseError(f"Quote this value; YAML reads part of it as syntax: {val!r}", line_no)

    lower = val.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("null", "~"):
        return None
    if re.fullmatch(r"[+-]?[0-9]+", val):
        return int(val)
    if re.fullmatch(r"[+-]?(?:[0-9]+\.[0-9]+|[0-9]+(?:\.[0-9]+)?[eE][+-]?[0-9]+)", val):
        return float(val)
    return val


def _parse_key(raw: str, line_no: int) -> str:
    val = raw.strip()
    if not val:
        raise YamlParseError("Empty mapping key", line_no)
    if val.startswith('"'):
        return _parse_double_quoted(val, line_no)
    if val.startswith("'"):
        return _parse_single_quoted(val, line_no)
    return val


def _fold_block_lines(lines: list[str]) -> str:
    """Fold YAML '>' block scalar lines."""
    if not lines:
        return ""
    paragraphs: list[str] = []
    current: list[str] = []
    for ln in lines:
        if ln == "":
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append("")
        elif ln.startswith(" ") or ln.startswith("\t"):
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append(ln)
        else:
            current.append(ln)
    if current:
        paragraphs.append(" ".join(current))
    return "\n".join(paragraphs)


def parse_yaml(text: str, start_line: int = 1) -> tuple[Any, dict[str, int]]:
    """Parse a YAML document into Python objects plus a dotted-key line map."""
    raw_lines = text.splitlines()
    indexed: list[tuple[int, int, str]] = []
    for offset, raw in enumerate(raw_lines):
        line_no = start_line + offset
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise YamlParseError("Tabs are not allowed for YAML indentation", line_no)
        stripped_no_comment = _strip_comment(raw)
        if not stripped_no_comment.strip():
            indexed.append((line_no, -1, ""))
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        indexed.append((line_no, indent, stripped_no_comment.lstrip(" ")))

    line_map: dict[str, int] = {}

    def next_non_blank(pos: int) -> int:
        while pos < len(indexed) and indexed[pos][1] == -1:
            pos += 1
        return pos

    def parse_block_scalar(pos: int, parent_indent: int, indicator: str) -> tuple[str, int]:
        style = indicator[0]
        chomp = indicator[1:] if len(indicator) > 1 else ""
        block_raw: list[tuple[int, str]] = []
        block_indent: int | None = None
        while pos < len(raw_lines):
            raw_line = raw_lines[pos]
            if raw_line.strip() == "":
                block_raw.append((start_line + pos, ""))
                pos += 1
                continue
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            elif indent < block_indent:
                raise YamlParseError(
                    f"Block scalar line indented by {indent} spaces, less than block indent {block_indent}",
                    start_line + pos,
                )
            block_raw.append((start_line + pos, raw_line[block_indent:]))
            pos += 1

        content_lines = [ln for _, ln in block_raw]
        trailing_blanks = 0
        while content_lines and content_lines[-1] == "":
            content_lines.pop()
            trailing_blanks += 1

        if style == ">":
            body = _fold_block_lines(content_lines)
        else:
            body = "\n".join(content_lines)

        if not content_lines:
            return "", pos
        if chomp == "-":
            return body, pos
        if chomp == "+":
            return body + "\n" * (trailing_blanks + 1), pos
        return body + "\n", pos

    def parse_sequence(pos: int, seq_indent: int, key_prefix: str) -> tuple[list[Any], int]:
        items: list[Any] = []
        while True:
            pos = next_non_blank(pos)
            if pos >= len(indexed):
                break
            line_no, indent, content = indexed[pos]
            if indent < seq_indent:
                break
            if indent > seq_indent:
                raise YamlParseError("Unexpected indentation inside sequence", line_no)
            if not (content == "-" or content.startswith("- ")):
                break
            rest = content[1:].strip() if len(content) > 1 else ""
            pos += 1
            if not rest:
                nxt = next_non_blank(pos)
                if nxt >= len(indexed) or indexed[nxt][1] <= seq_indent:
                    items.append(None)
                else:
                    val, pos = parse_node(nxt, key_prefix, parent_indent=seq_indent)
                    items.append(val)
            elif rest in ("|", "|-", "|+", ">", ">-", ">+"):
                val, pos = parse_block_scalar(pos, seq_indent, rest)
                items.append(val)
            else:
                colon = _find_key_colon(rest, line_no)
                if colon >= 0 and not rest.startswith(("{", "[", '"', "'")):
                    # Inline mapping started on the '- key: value' line
                    sub_key = _parse_key(rest[:colon], line_no)
                    sub_val_str = rest[colon + 1 :].strip()
                    item_map: dict[str, Any] = {}
                    item_indent = seq_indent + 2
                    if sub_val_str in ("|", "|-", "|+", ">", ">-", ">+"):
                        item_map[sub_key], pos = parse_block_scalar(pos, item_indent, sub_val_str)
                    elif sub_val_str == "":
                        nxt = next_non_blank(pos)
                        if nxt < len(indexed) and indexed[nxt][1] > seq_indent:
                            item_map[sub_key], pos = parse_node(nxt, key_prefix, parent_indent=seq_indent)
                        else:
                            item_map[sub_key] = None
                    else:
                        item_map[sub_key] = _parse_scalar(sub_val_str, line_no)
                    nxt = next_non_blank(pos)
                    if nxt < len(indexed) and indexed[nxt][1] > seq_indent:
                        extra, pos = parse_mapping(nxt, indexed[nxt][1], key_prefix)
                        item_map.update(extra)
                    items.append(item_map)
                else:
                    val = _parse_scalar(rest, line_no)
                    if isinstance(val, str) and not rest.startswith(('"', "'", "[", "{")):
                        cont_parts = [val]
                        while True:
                            nxt = next_non_blank(pos)
                            if nxt >= len(indexed):
                                break
                            nxt_line, nxt_indent, nxt_content = indexed[nxt]
                            if nxt_indent <= seq_indent:
                                break
                            if nxt_content == "-" or nxt_content.startswith("- "):
                                break
                            if _find_key_colon(nxt_content, nxt_line) >= 0:
                                break
                            cont_parts.append(nxt_content)
                            pos = nxt + 1
                        val = " ".join(cont_parts)
                    items.append(val)
        return items, pos

    def parse_mapping(pos: int, map_indent: int, key_prefix: str) -> tuple[dict[str, Any], int]:
        mapping: dict[str, Any] = {}
        while True:
            pos = next_non_blank(pos)
            if pos >= len(indexed):
                break
            line_no, indent, content = indexed[pos]
            if indent < map_indent:
                break
            if indent > map_indent:
                raise YamlParseError("Unexpected indentation inside mapping", line_no)
            if content == "-" or content.startswith("- "):
                break
            colon = _find_key_colon(content, line_no)
            if colon < 0:
                raise YamlParseError(f"Expected 'key: value' mapping entry, got {content!r}", line_no)
            key = _parse_key(content[:colon], line_no)
            if key in mapping:
                raise YamlParseError(f"Duplicate mapping key {key!r}", line_no)
            full_key = f"{key_prefix}.{key}" if key_prefix else key
            line_map[full_key] = line_no
            val_str = content[colon + 1 :].strip()
            pos += 1

            if val_str in ("|", "|-", "|+", ">", ">-", ">+"):
                val, pos = parse_block_scalar(pos, map_indent, val_str)
                mapping[key] = val
            elif val_str == "":
                nxt = next_non_blank(pos)
                if nxt >= len(indexed):
                    mapping[key] = None
                else:
                    _, nxt_indent, nxt_content = indexed[nxt]
                    if nxt_indent > map_indent:
                        val, pos = parse_node(nxt, full_key, parent_indent=map_indent)
                        mapping[key] = val
                    elif nxt_indent == map_indent and (nxt_content == "-" or nxt_content.startswith("- ")):
                        val, pos = parse_sequence(nxt, nxt_indent, full_key)
                        mapping[key] = val
                    else:
                        mapping[key] = None
            else:
                val = _parse_scalar(val_str, line_no)
                # Fold plain multiline scalar continuations when unquoted string
                if isinstance(val, str) and not val_str.startswith(('"', "'", "[", "{")):
                    cont_parts = [val]
                    while True:
                        nxt = next_non_blank(pos)
                        if nxt >= len(indexed):
                            break
                        _, nxt_indent, nxt_content = indexed[nxt]
                        if nxt_indent <= map_indent:
                            break
                        if nxt_content == "-" or nxt_content.startswith("- "):
                            break
                        if _find_key_colon(nxt_content, indexed[nxt][0]) >= 0:
                            break
                        cont_parts.append(nxt_content)
                        pos = nxt + 1
                    val = " ".join(cont_parts)
                mapping[key] = val
        return mapping, pos

    def parse_node(pos: int, key_prefix: str, parent_indent: int = -1) -> tuple[Any, int]:
        line_no, indent, content = indexed[pos]
        if content == "-" or content.startswith("- "):
            return parse_sequence(pos, indent, key_prefix)
        if _find_key_colon(content, line_no) >= 0:
            return parse_mapping(pos, indent, key_prefix)
        val = _parse_scalar(content, line_no)
        pos += 1
        if isinstance(val, str) and not content.startswith(('"', "'", "[", "{")):
            min_cont_indent = parent_indent + 1 if parent_indent >= 0 else indent
            cont_parts = [val]
            while True:
                nxt = next_non_blank(pos)
                if nxt >= len(indexed):
                    break
                nxt_line, nxt_indent, nxt_content = indexed[nxt]
                if nxt_indent < min_cont_indent:
                    break
                if nxt_indent == indent and (nxt_content == "-" or nxt_content.startswith("- ")):
                    break
                if _find_key_colon(nxt_content, nxt_line) >= 0:
                    break
                cont_parts.append(nxt_content)
                pos = nxt + 1
            val = " ".join(cont_parts)
        return val, pos

    first = next_non_blank(0)
    if first >= len(indexed):
        return {}, line_map
    value, end_pos = parse_node(first, "")
    trailing = next_non_blank(end_pos)
    if trailing < len(indexed):
        raise YamlParseError("Unexpected trailing YAML content", indexed[trailing][0])
    return value, line_map


# ---------------------------------------------------------------------------
# Path containment, Markdown link parsing, and skill validation
# ---------------------------------------------------------------------------

def _is_within(child: Path, root: Path) -> bool:
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def _detect_allowed_root(skill_dir_real: Path) -> Path:
    """Allow plugin-sibling links only when inside a verified plugin package."""
    parent = skill_dir_real.parent
    if parent.name == "skills":
        plugin_candidate = parent.parent
        has_codex = (plugin_candidate / ".codex-plugin" / "plugin.json").is_file()
        has_claude = (plugin_candidate / ".claude-plugin" / "plugin.json").is_file()
        if has_codex or has_claude:
            return Path(os.path.realpath(plugin_candidate))
    return skill_dir_real


def _make_finding(
    *,
    code: str,
    severity: str,
    host: str,
    path: str,
    message: str,
    action: str,
    line: int | None = None,
    field: str | None = None,
    allowed: Any = None,
) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "code": code,
        "severity": severity,
        "host": host,
        "path": path,
        "message": message,
        "action": action,
    }
    if line is not None:
        finding["line"] = line
    if field is not None:
        finding["field"] = field
    if allowed is not None:
        finding["allowed"] = allowed
    return finding


def _rel_display(path: Path, skill_dir_real: Path) -> str:
    try:
        return path.relative_to(skill_dir_real).as_posix()
    except ValueError:
        return path.name


def _scan_symlinks(skill_dir_real: Path, allowed_root: Path, findings: list[dict[str, Any]]) -> None:
    """Check all symlinks inside the skill directory stay within allowed_root."""
    for current_root, dirnames, filenames in os.walk(skill_dir_real, followlinks=False):
        current = Path(current_root)
        # Check directory symlinks and prune them from traversal
        keep_dirs: list[str] = []
        for name in sorted(dirnames):
            entry = current / name
            if entry.is_symlink():
                _check_symlink(entry, skill_dir_real, allowed_root, findings)
            else:
                keep_dirs.append(name)
        dirnames[:] = keep_dirs
        for name in sorted(filenames):
            entry = current / name
            if entry.is_symlink():
                _check_symlink(entry, skill_dir_real, allowed_root, findings)


def _check_symlink(
    entry: Path,
    skill_dir_real: Path,
    allowed_root: Path,
    findings: list[dict[str, Any]],
) -> None:
    rel = _rel_display(entry, skill_dir_real)
    try:
        resolved = Path(os.path.realpath(entry))
    except OSError:
        findings.append(
            _make_finding(
                code="broken_symlink",
                severity="error",
                host="portable",
                path=rel,
                message=f"Symlink '{rel}' cannot be resolved.",
                action="Remove the broken symlink or point it to a file inside the skill directory.",
            )
        )
        return
    if not _is_within(resolved, allowed_root):
        findings.append(
            _make_finding(
                code="symlink_escapes_root",
                severity="error",
                host="portable",
                path=rel,
                message=f"Symlink '{rel}' resolves outside the allowed package root.",
                action="Replace the escaping symlink with a bundled file inside the skill directory.",
            )
        )
    elif not resolved.exists():
        findings.append(
            _make_finding(
                code="broken_symlink",
                severity="error",
                host="portable",
                path=rel,
                message=f"Symlink '{rel}' points to a missing target.",
                action="Fix the symlink target or remove the broken symlink.",
            )
        )


def _extract_frontmatter(text: str) -> tuple[str | None, str, int]:
    """Return (frontmatter_text, body_text, frontmatter_start_line) or (None, text, 1)."""
    lines = text.splitlines(keepends=True)
    if not lines or not re.fullmatch(r"---[ \t]*\r?\n?", lines[0]):
        return None, text, 1
    for idx in range(1, len(lines)):
        if re.fullmatch(r"---[ \t]*\r?\n?", lines[idx]):
            fm_text = "".join(lines[1:idx])
            body_text = "".join(lines[idx + 1 :])
            return fm_text, body_text, 2
    return None, text, 1


def _strip_inline_code(line: str) -> str:
    """Replace inline code spans (`...`) with spaces to avoid false link matches."""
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


LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


def _iter_markdown_links(text: str) -> list[tuple[int, str]]:
    """Return (line_number, raw_target) for links outside fenced and inline code."""
    results: list[tuple[int, str]] = []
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
        if fence_char is not None:
            continue
        cleaned = _strip_inline_code(line)
        for match in LINK_RE.finditer(cleaned):
            raw = match.group(1).strip()
            # Strip optional title: target "title" or target 'title'
            raw = re.sub(r"""\s+(['"]).*\1\s*$""", "", raw).strip()
            if raw.startswith("<") and raw.endswith(">"):
                raw = raw[1:-1].strip()
            results.append((line_no, raw))
    return results


def _validate_links_in_file(
    md_path: Path,
    skill_dir_real: Path,
    allowed_root: Path,
    findings: list[dict[str, Any]],
) -> set[Path]:
    """Validate local links in md_path and return resolved local target paths."""
    rel = _rel_display(md_path, skill_dir_real)
    try:
        text = md_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        findings.append(
            _make_finding(
                code="unreadable_file",
                severity="error",
                host="portable",
                path=rel,
                message=f"Could not read '{rel}' as UTF-8 ({type(exc).__name__}).",
                action="Ensure the file is readable UTF-8 text.",
            )
        )
        return set()

    resolved_targets: set[Path] = set()
    for line_no, raw_target in _iter_markdown_links(text):
        target = raw_target.split("#", 1)[0].strip()
        if not target:
            continue
        if re.match(r"^file:", target, re.IGNORECASE):
            findings.append(
                _make_finding(
                    code="file_uri_link",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Link '{raw_target}' uses a file: URI.",
                    action="Replace the file: URI with a package-relative path.",
                )
            )
            continue
        if SCHEME_RE.match(target):
            # External URL (https:, http:, mailto:, etc.)
            continue
        if os.path.isabs(target):
            findings.append(
                _make_finding(
                    code="link_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Link '{target}' uses an absolute path outside the allowed root.",
                    action="Replace the absolute path with a relative path inside the skill or plugin package.",
                )
            )
            continue

        lexical = Path(os.path.normpath(os.path.join(str(md_path.parent), target)))
        if not _is_within(lexical, allowed_root):
            findings.append(
                _make_finding(
                    code="link_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Link '{target}' traverses outside the allowed package root.",
                    action="Keep local links inside the skill directory or owning plugin package.",
                )
            )
            continue

        if not lexical.exists() and not lexical.is_symlink():
            findings.append(
                _make_finding(
                    code="broken_local_link",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Local link target '{target}' does not exist.",
                    action=f"Create '{target}' or update the link in '{rel}' to point to an existing bundled file.",
                )
            )
            continue

        real_target = Path(os.path.realpath(lexical))
        if not _is_within(real_target, allowed_root):
            findings.append(
                _make_finding(
                    code="symlink_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Link '{target}' resolves via symlink outside the allowed package root.",
                    action="Replace the escaping symlink with a bundled file inside the allowed root.",
                )
            )
            continue

        if not real_target.exists():
            findings.append(
                _make_finding(
                    code="broken_local_link",
                    severity="error",
                    host="portable",
                    path=rel,
                    line=line_no,
                    message=f"Link '{target}' resolves to a missing target.",
                    action=f"Repair or remove the broken link '{target}' in '{rel}'.",
                )
            )
            continue

        resolved_targets.add(real_target)
    return resolved_targets


def _is_non_empty_string_or_list(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return all(isinstance(item, str) and bool(item.strip()) for item in value)
    return False


def _read_openai_yaml(
    skill_dir_real: Path,
    allowed_root: Path,
    findings: list[dict[str, Any]],
    record_errors: bool,
) -> tuple[dict[str, Any] | None, dict[str, int], bool]:
    """Read and parse agents/openai.yaml if present. Returns (data, line_map, exists)."""
    openai_path = skill_dir_real / OPENAI_METADATA_RELPATH
    if not openai_path.exists() and not openai_path.is_symlink():
        return None, {}, False

    real_path = Path(os.path.realpath(openai_path))
    if not _is_within(real_path, allowed_root):
        if record_errors:
            findings.append(
                _make_finding(
                    code="symlink_escapes_root",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    message=f"'{OPENAI_METADATA_RELPATH}' resolves outside the allowed package root.",
                    action="Store agents/openai.yaml as a regular file inside the skill directory.",
                )
            )
        return None, {}, True

    if not real_path.is_file():
        if record_errors:
            findings.append(
                _make_finding(
                    code="unreadable_file",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    message=f"'{OPENAI_METADATA_RELPATH}' is not a regular file.",
                    action="Replace agents/openai.yaml with a regular UTF-8 YAML file.",
                )
            )
        return None, {}, True

    try:
        raw = real_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        if record_errors:
            findings.append(
                _make_finding(
                    code="unreadable_file",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    message=f"Could not read '{OPENAI_METADATA_RELPATH}' ({type(exc).__name__}).",
                    action="Ensure agents/openai.yaml is readable UTF-8 text.",
                )
            )
        return None, {}, True

    try:
        parsed, line_map = parse_yaml(raw, start_line=1)
    except YamlParseError as exc:
        if record_errors:
            findings.append(
                _make_finding(
                    code="invalid_openai_yaml",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=exc.line,
                    message=f"Invalid YAML in '{OPENAI_METADATA_RELPATH}': {exc.message}",
                    action="Fix the YAML syntax in agents/openai.yaml.",
                )
            )
        return None, {}, True

    if not isinstance(parsed, dict):
        if record_errors:
            findings.append(
                _make_finding(
                    code="openai_yaml_not_mapping",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=1,
                    message=f"'{OPENAI_METADATA_RELPATH}' root must be a YAML mapping.",
                    action="Format agents/openai.yaml as top-level key-value sections ('interface:', 'policy:').",
                )
            )
        return None, {}, True

    return parsed, line_map, True


def lint_skill(skill_dir_arg: str | Path, host: str = "portable") -> dict[str, Any]:
    """Lint a skill directory and return a structured report dictionary."""
    if host not in VALID_HOSTS:
        raise ValueError(f"Unsupported host: {host!r}")

    raw_path = Path(skill_dir_arg)
    skill_dir_real = Path(os.path.realpath(raw_path))
    allowed_root = _detect_allowed_root(skill_dir_real)
    findings: list[dict[str, Any]] = []

    # 1. Symlink containment scan across skill directory
    _scan_symlinks(skill_dir_real, allowed_root, findings)

    # 2. Required SKILL.md presence and readability
    skill_md = skill_dir_real / "SKILL.md"
    if not skill_md.exists() and not skill_md.is_symlink():
        findings.append(
            _make_finding(
                code="missing_skill_md",
                severity="error",
                host="portable",
                path="SKILL.md",
                message="Required file 'SKILL.md' is missing from the skill directory.",
                action="Create 'SKILL.md' with YAML frontmatter containing 'name' and 'description'.",
            )
        )
        return _finalize_report(skill_dir_real, allowed_root, host, findings)

    skill_md_real = Path(os.path.realpath(skill_md))
    if not _is_within(skill_md_real, allowed_root):
        return _finalize_report(skill_dir_real, allowed_root, host, findings)

    try:
        st = os.stat(skill_md_real)
        if not stat.S_ISREG(st.st_mode):
            raise OSError("SKILL.md is not a regular file")
        skill_text = skill_md_real.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        findings.append(
            _make_finding(
                code="unreadable_file",
                severity="error",
                host="portable",
                path="SKILL.md",
                message=f"Could not read 'SKILL.md' as UTF-8 ({type(exc).__name__}).",
                action="Ensure 'SKILL.md' is a readable regular UTF-8 file.",
            )
        )
        return _finalize_report(skill_dir_real, allowed_root, host, findings)

    # 3. Portable frontmatter extraction and parsing
    fm_text, body_text, fm_start_line = _extract_frontmatter(skill_text)
    fm_data: dict[str, Any] | None = None
    fm_lines: dict[str, int] = {}

    if fm_text is None:
        findings.append(
            _make_finding(
                code="missing_frontmatter",
                severity="error",
                host="portable",
                path="SKILL.md",
                line=1,
                message="SKILL.md must begin with YAML frontmatter enclosed by '---' lines.",
                action="Add YAML frontmatter at the top of SKILL.md with 'name' and 'description'.",
            )
        )
    else:
        try:
            parsed_fm, fm_lines = parse_yaml(fm_text, start_line=fm_start_line)
            if not isinstance(parsed_fm, dict):
                findings.append(
                    _make_finding(
                        code="frontmatter_not_mapping",
                        severity="error",
                        host="portable",
                        path="SKILL.md",
                        line=fm_start_line,
                        message="YAML frontmatter must be a key-value mapping.",
                        action="Replace frontmatter with key-value fields including 'name' and 'description'.",
                    )
                )
            else:
                fm_data = parsed_fm
        except YamlParseError as exc:
            findings.append(
                _make_finding(
                    code="invalid_frontmatter_yaml",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=exc.line,
                    message=f"Invalid YAML frontmatter: {exc.message}",
                    action="Fix the YAML syntax in SKILL.md frontmatter.",
                )
            )

    if fm_data is not None:
        _validate_portable_frontmatter(fm_data, fm_lines, skill_dir_real.name, host, findings)

    # 4. Body length advisory
    body_lines = len(body_text.splitlines())
    if body_lines > BODY_ADVISORY_MAX_LINES:
        findings.append(
            _make_finding(
                code="body_exceeds_advisory_lines",
                severity="warning",
                host="portable",
                path="SKILL.md",
                message=(
                    f"SKILL.md body has {body_lines} lines, exceeding the "
                    f"{BODY_ADVISORY_MAX_LINES}-line progressive-disclosure recommendation."
                ),
                allowed=f"<= {BODY_ADVISORY_MAX_LINES} lines (advisory)",
                action="Move detailed conditional procedures to directly linked files under references/.",
            )
        )

    # 5. Local markdown link validation + multi-hop reference check
    skill_md_targets = _validate_links_in_file(skill_md_real, skill_dir_real, allowed_root, findings)
    refs_dir = skill_dir_real / "references"
    if refs_dir.is_dir() and not refs_dir.is_symlink():
        direct_ref_targets = {
            target for target in skill_md_targets if _is_within(target, refs_dir)
        }
        for ref_md in sorted(refs_dir.rglob("*.md")):
            if ref_md.is_symlink():
                continue
            ref_real = Path(os.path.realpath(ref_md))
            ref_targets = _validate_links_in_file(ref_real, skill_dir_real, allowed_root, findings)
            for target in sorted(ref_targets):
                if target != ref_real and _is_within(target, refs_dir) and target not in direct_ref_targets:
                    findings.append(
                        _make_finding(
                            code="multi_hop_reference_chain",
                            severity="warning",
                            host="portable",
                            path=_rel_display(ref_real, skill_dir_real),
                            message=(
                                f"Reference '{_rel_display(ref_real, skill_dir_real)}' links to "
                                f"'{_rel_display(target, skill_dir_real)}', which is not linked directly from SKILL.md."
                            ),
                            action=(
                                f"Link '{_rel_display(target, skill_dir_real)}' directly from SKILL.md "
                                "with its load condition."
                            ),
                        )
                    )

    # Links in every other bundled Markdown file, such as assets/ or templates/
    for other_md in sorted(skill_dir_real.rglob("*.md")):
        if other_md != skill_md_real and not other_md.is_symlink() and not _is_within(other_md, refs_dir):
            _validate_links_in_file(other_md, skill_dir_real, allowed_root, findings)

    # 6. Host adapters
    check_anthropic = host in ("anthropic", "all")
    check_openai = host in ("openai", "all")

    openai_data: dict[str, Any] | None = None
    openai_lines: dict[str, int] = {}
    openai_exists = False
    if check_openai or check_anthropic:
        openai_data, openai_lines, openai_exists = _read_openai_yaml(
            skill_dir_real, allowed_root, findings, record_errors=check_openai
        )

    if check_anthropic and fm_data is not None:
        _validate_anthropic(fm_data, fm_lines, openai_data, openai_lines, findings)

    if check_openai:
        _validate_openai(
            fm_data,
            fm_lines,
            openai_data,
            openai_lines,
            openai_exists,
            findings,
            already_checked_cross_posture=check_anthropic,
        )

    return _finalize_report(skill_dir_real, allowed_root, host, findings)


def _validate_portable_frontmatter(
    fm_data: dict[str, Any],
    fm_lines: dict[str, int],
    dir_name: str,
    host: str,
    findings: list[dict[str, Any]],
) -> None:
    # name
    if "name" not in fm_data or fm_data["name"] is None or (isinstance(fm_data["name"], str) and not fm_data["name"].strip()):
        findings.append(
            _make_finding(
                code="missing_name",
                severity="error",
                host="portable",
                path="SKILL.md",
                line=fm_lines.get("name", 2),
                field="name",
                message="Frontmatter is missing required non-empty 'name'.",
                action=f"Add 'name: {dir_name}' to SKILL.md frontmatter.",
            )
        )
    elif not isinstance(fm_data["name"], str):
        findings.append(
            _make_finding(
                code="invalid_name_type",
                severity="error",
                host="portable",
                path="SKILL.md",
                line=fm_lines.get("name"),
                field="name",
                allowed="string",
                message=f"Frontmatter 'name' must be a string, got {type(fm_data['name']).__name__}.",
                action=f"Set frontmatter 'name' to a string matching '{dir_name}'.",
            )
        )
    else:
        name = fm_data["name"]
        if not (NAME_MIN_LENGTH <= len(name) <= NAME_MAX_LENGTH):
            findings.append(
                _make_finding(
                    code="invalid_name_length",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("name"),
                    field="name",
                    allowed=f"{NAME_MIN_LENGTH}-{NAME_MAX_LENGTH} characters",
                    message=f"Skill name '{name}' has length {len(name)} (allowed {NAME_MIN_LENGTH}-{NAME_MAX_LENGTH}).",
                    action="Shorten 'name' to 1-64 lowercase ASCII letters, digits, and single hyphens.",
                )
            )
        if not NAME_REGEX.fullmatch(name):
            findings.append(
                _make_finding(
                    code="invalid_name_format",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("name"),
                    field="name",
                    allowed=NAME_REGEX_STR,
                    message=(
                        f"Skill name '{name}' violates portable naming rules "
                        "(lowercase ASCII letters, digits, single hyphens; no leading/trailing/consecutive hyphens)."
                    ),
                    action="Rename the skill and its directory to match ^[a-z0-9]+(?:-[a-z0-9]+)*$.",
                )
            )
        if name != dir_name:
            findings.append(
                _make_finding(
                    code="name_dir_mismatch",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("name"),
                    field="name",
                    allowed=dir_name,
                    message=f"Frontmatter name '{name}' does not match parent directory '{dir_name}'.",
                    action=f"Set frontmatter 'name' to '{dir_name}' or rename the directory to '{name}'.",
                )
            )

    # description
    if "description" not in fm_data or fm_data["description"] is None or (
        isinstance(fm_data["description"], str) and not fm_data["description"].strip()
    ):
        findings.append(
            _make_finding(
                code="missing_description",
                severity="error",
                host="portable",
                path="SKILL.md",
                line=fm_lines.get("description", 2),
                field="description",
                message="Frontmatter is missing required non-empty 'description'.",
                action="Add a concise 'description' stating what the skill does and when to use it.",
            )
        )
    elif not isinstance(fm_data["description"], str):
        findings.append(
            _make_finding(
                code="invalid_description_type",
                severity="error",
                host="portable",
                path="SKILL.md",
                line=fm_lines.get("description"),
                field="description",
                allowed="string",
                message=f"Frontmatter 'description' must be a string, got {type(fm_data['description']).__name__}.",
                action="Set frontmatter 'description' to a plain string.",
            )
        )
    else:
        desc = fm_data["description"].strip()
        if len(desc) > DESCRIPTION_MAX_LENGTH:
            findings.append(
                _make_finding(
                    code="description_too_long",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("description"),
                    field="description",
                    allowed=f"<= {DESCRIPTION_MAX_LENGTH} characters",
                    message=f"Frontmatter 'description' is {len(desc)} characters (max {DESCRIPTION_MAX_LENGTH}).",
                    action=f"Trim 'description' to at most {DESCRIPTION_MAX_LENGTH} characters.",
                )
            )
        elif len(desc) > DESCRIPTION_ADVISORY_MAX_LENGTH:
            findings.append(
                _make_finding(
                    code="description_advisory_length",
                    severity="warning",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("description"),
                    field="description",
                    allowed=f"<= {DESCRIPTION_ADVISORY_MAX_LENGTH} characters (advisory; hard max {DESCRIPTION_MAX_LENGTH})",
                    message=(
                        f"Frontmatter 'description' is {len(desc)} characters; "
                        f"prefer <= {DESCRIPTION_ADVISORY_MAX_LENGTH} for concise catalog listings."
                    ),
                    action="Lead with the primary use case and trim filler if listing truncation is a concern.",
                )
            )

    # compatibility
    if "compatibility" in fm_data and fm_data["compatibility"] is not None:
        compat = fm_data["compatibility"]
        if not isinstance(compat, str):
            findings.append(
                _make_finding(
                    code="invalid_compatibility_type",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("compatibility"),
                    field="compatibility",
                    allowed="string",
                    message=f"Frontmatter 'compatibility' must be a string, got {type(compat).__name__}.",
                    action="Set 'compatibility' to a short string describing environment requirements.",
                )
            )
        elif len(compat) > COMPATIBILITY_MAX_LENGTH:
            findings.append(
                _make_finding(
                    code="compatibility_too_long",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("compatibility"),
                    field="compatibility",
                    allowed=f"<= {COMPATIBILITY_MAX_LENGTH} characters",
                    message=f"Frontmatter 'compatibility' is {len(compat)} characters (max {COMPATIBILITY_MAX_LENGTH}).",
                    action=f"Shorten 'compatibility' to at most {COMPATIBILITY_MAX_LENGTH} characters.",
                )
            )

    # license
    if "license" in fm_data and fm_data["license"] is not None:
        if not isinstance(fm_data["license"], str) or not fm_data["license"].strip():
            findings.append(
                _make_finding(
                    code="invalid_license_type",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("license"),
                    field="license",
                    allowed="non-empty string",
                    message="Frontmatter 'license' must be a non-empty string.",
                    action="Set 'license' to an SPDX identifier or license reference string.",
                )
            )

    # metadata
    if "metadata" in fm_data and fm_data["metadata"] is not None:
        meta = fm_data["metadata"]
        if not isinstance(meta, dict):
            findings.append(
                _make_finding(
                    code="invalid_metadata_type",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("metadata"),
                    field="metadata",
                    allowed="mapping[string, string]",
                    message=f"Frontmatter 'metadata' must be a mapping, got {type(meta).__name__}.",
                    action="Replace 'metadata' with a flat string-to-string YAML mapping.",
                )
            )
        else:
            for key, value in meta.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    findings.append(
                        _make_finding(
                            code="invalid_metadata_entry_type",
                            severity="error",
                            host="portable",
                            path="SKILL.md",
                            line=fm_lines.get(f"metadata.{key}", fm_lines.get("metadata")),
                            field=f"metadata.{key}",
                            allowed="string",
                            message=(
                                f"Frontmatter 'metadata.{key}' must be a string, "
                                f"got {type(value).__name__}."
                            ),
                            action=f"Quote or convert 'metadata.{key}' to a string value.",
                        )
                    )

    # allowed-tools
    if "allowed-tools" in fm_data and fm_data["allowed-tools"] is not None:
        if not _is_non_empty_string_or_list(fm_data["allowed-tools"]):
            findings.append(
                _make_finding(
                    code="invalid_allowed_tools_type",
                    severity="error",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("allowed-tools"),
                    field="allowed-tools",
                    allowed="non-empty string or list of non-empty strings",
                    message="Frontmatter 'allowed-tools' must be a non-empty string or list of non-empty strings.",
                    action="Provide tool names as a YAML list of strings or a space-delimited string.",
                )
            )

        elif host == "portable" and isinstance(fm_data["allowed-tools"], list):
            findings.append(
                _make_finding(
                    code="nonportable_allowed_tools",
                    severity="warning",
                    host="portable",
                    path="SKILL.md",
                    line=fm_lines.get("allowed-tools"),
                    field="allowed-tools",
                    message="Claude accepts a YAML list. The portable experimental field uses a string.",
                    action="Use a space-delimited string for portable tool names.",
                )
            )

    # Unknown frontmatter fields check
    if host in ("anthropic", "all"):
        known_fields = set(PORTABLE_ALL_FIELDS) | set(ANTHROPIC_FRONTMATTER_FIELDS)
        allowed_desc = sorted(known_fields)
    elif host == "openai":
        known_fields = set(PORTABLE_ALL_FIELDS) | {"disable-model-invocation"}
        allowed_desc = sorted(known_fields)
    else:
        known_fields = set(PORTABLE_ALL_FIELDS)
        allowed_desc = list(PORTABLE_ALL_FIELDS)

    for key in fm_data:
        if key not in known_fields:
            extra_hint = (
                " (recognized Anthropic host field; rerun with --host anthropic or --host all)"
                if key in ANTHROPIC_FRONTMATTER_FIELDS
                else ""
            )
            findings.append(
                _make_finding(
                    code="unknown_frontmatter_field",
                    severity="warning",
                    host="portable" if host in ("portable", "openai") else "anthropic",
                    path="SKILL.md",
                    line=fm_lines.get(key),
                    field=key,
                    allowed=allowed_desc,
                    message=f"Unknown frontmatter field '{key}' for --host {host}{extra_hint}.",
                    action=f"Remove '{key}', move custom data into 'metadata', or validate with the owning host adapter.",
                )
            )


def _validate_anthropic(
    fm_data: dict[str, Any],
    fm_lines: dict[str, int],
    openai_data: dict[str, Any] | None,
    openai_lines: dict[str, int],
    findings: list[dict[str, Any]],
) -> None:
    for field in ANTHROPIC_BOOLEAN_FIELDS:
        if field in fm_data:
            if not isinstance(fm_data[field], bool):
                findings.append(
                    _make_finding(
                        code="invalid_boolean_field",
                        severity="error",
                        host="anthropic",
                        path="SKILL.md",
                        line=fm_lines.get(field),
                        field=field,
                        allowed=[True, False],
                        message=f"Frontmatter '{field}' must be a boolean, got {type(fm_data[field]).__name__}.",
                        action=f"Set '{field}' to unquoted true or false.",
                    )
                )

    if "context" in fm_data:
        ctx = fm_data["context"]
        if not isinstance(ctx, str) or ctx not in ANTHROPIC_CONTEXT_VALUES:
            findings.append(
                _make_finding(
                    code="invalid_context_value",
                    severity="error",
                    host="anthropic",
                    path="SKILL.md",
                    line=fm_lines.get("context"),
                    field="context",
                    allowed=list(ANTHROPIC_CONTEXT_VALUES),
                    message=f"Frontmatter 'context' value {ctx!r} is not allowed.",
                    action=f"Set 'context' to one of {', '.join(ANTHROPIC_CONTEXT_VALUES)} or omit it.",
                )
            )

    for field in ANTHROPIC_STRING_FIELDS:
        if field in fm_data:
            val = fm_data[field]
            if not isinstance(val, str) or not val.strip():
                findings.append(
                    _make_finding(
                        code="invalid_string_field",
                        severity="error",
                        host="anthropic",
                        path="SKILL.md",
                        line=fm_lines.get(field),
                        field=field,
                        allowed="non-empty string",
                        message=f"Frontmatter '{field}' must be a non-empty string.",
                        action=f"Provide a non-empty string for '{field}' or remove it.",
                    )
                )

    if "agent" in fm_data and fm_data.get("context") != "fork":
        findings.append(
            _make_finding(
                code="agent_without_fork_context",
                severity="warning",
                host="anthropic",
                path="SKILL.md",
                line=fm_lines.get("agent"),
                field="agent",
                message="Frontmatter sets 'agent' without 'context: fork'.",
                action="Add 'context: fork' if the skill should run in a forked subagent, or remove 'agent'.",
            )
        )

    for field in ANTHROPIC_STRING_OR_LIST_FIELDS:
        if field in PORTABLE_ALL_FIELDS:
            continue
        if field in fm_data and not _is_non_empty_string_or_list(fm_data[field]):
            findings.append(
                _make_finding(
                    code="invalid_field_type",
                    severity="error",
                    host="anthropic",
                    path="SKILL.md",
                    line=fm_lines.get(field),
                    field=field,
                    allowed="non-empty string or list of non-empty strings",
                    message=f"Frontmatter '{field}' must be a non-empty string or list of non-empty strings.",
                    action=f"Format '{field}' as a non-empty string or YAML list of strings.",
                )
            )

    # Cross-host posture conflict check when agents/openai.yaml also exists
    if openai_data is not None and isinstance(openai_data.get("policy"), dict):
        policy = openai_data["policy"]
        claude_disabled = fm_data.get("disable-model-invocation") is True
        allow_implicit = policy.get("allow_implicit_invocation")
        if claude_disabled and allow_implicit is True:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="all",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.allow_implicit_invocation", fm_lines.get("disable-model-invocation")),
                    field="policy.allow_implicit_invocation",
                    allowed=False,
                    message=(
                        "SKILL.md sets 'disable-model-invocation: true' but "
                        "agents/openai.yaml sets 'policy.allow_implicit_invocation: true'."
                    ),
                    action=(
                        "Align invocation posture: set 'policy.allow_implicit_invocation: false' and "
                        "'policy.invocation_posture: explicit_only', or remove 'disable-model-invocation: true'."
                    ),
                )
            )


def _validate_openai(
    fm_data: dict[str, Any] | None,
    fm_lines: dict[str, int],
    openai_data: dict[str, Any] | None,
    openai_lines: dict[str, int],
    openai_exists: bool,
    findings: list[dict[str, Any]],
    *,
    already_checked_cross_posture: bool,
) -> None:
    if not openai_exists:
        findings.append(
            _make_finding(
                code="missing_openai_metadata",
                severity="warning",
                host="openai",
                path=OPENAI_METADATA_RELPATH,
                message=f"Optional Codex metadata file '{OPENAI_METADATA_RELPATH}' is not present.",
                action=(
                    "Add agents/openai.yaml with 'interface' (display_name, short_description, default_prompt) "
                    "and 'policy' if targeting Codex/OpenAI."
                ),
            )
        )
        return

    if openai_data is None:
        return

    # Codex permits policy-only adapters. The project posture opts into the full UI contract.
    policy = openai_data.get("policy")
    require_ui = isinstance(policy, dict) and "invocation_posture" in policy
    if require_ui and "interface" not in openai_data:
        findings.append(
            _make_finding(
                code="missing_openai_interface",
                severity="error",
                host="openai",
                path=OPENAI_METADATA_RELPATH,
                line=1,
                field="interface",
                message=f"'{OPENAI_METADATA_RELPATH}' is missing required 'interface' mapping.",
                action="Add an 'interface:' section with display_name, short_description, and default_prompt.",
            )
        )
    elif "interface" in openai_data and not isinstance(openai_data["interface"], dict):
        findings.append(
            _make_finding(
                code="invalid_openai_interface_type",
                severity="error",
                host="openai",
                path=OPENAI_METADATA_RELPATH,
                line=openai_lines.get("interface", 1),
                field="interface",
                allowed="mapping",
                message=f"'interface' in '{OPENAI_METADATA_RELPATH}' must be a mapping.",
                action="Define 'interface:' as a YAML mapping with display_name, short_description, and default_prompt.",
            )
        )
    elif "interface" in openai_data:
        interface = openai_data["interface"]
        for req_field in OPENAI_REQUIRED_INTERFACE_FIELDS:
            dotted = f"interface.{req_field}"
            if req_field not in interface and not require_ui:
                continue
            if req_field not in interface:
                findings.append(
                    _make_finding(
                        code="missing_openai_interface_field",
                        severity="error",
                        host="openai",
                        path=OPENAI_METADATA_RELPATH,
                        line=openai_lines.get("interface", 1),
                        field=dotted,
                        allowed="non-empty string",
                        message=f"Missing required field '{dotted}' in '{OPENAI_METADATA_RELPATH}'.",
                        action=f"Add a non-empty string for '{dotted}'.",
                    )
                )
            elif not isinstance(interface[req_field], str) or not interface[req_field].strip():
                findings.append(
                    _make_finding(
                        code="invalid_openai_interface_field_type",
                        severity="error",
                        host="openai",
                        path=OPENAI_METADATA_RELPATH,
                        line=openai_lines.get(dotted, openai_lines.get("interface", 1)),
                        field=dotted,
                        allowed="non-empty string",
                        message=f"Field '{dotted}' must be a non-empty string.",
                        action=f"Set '{dotted}' to a non-empty string.",
                    )
                )
        for opt_field in OPENAI_OPTIONAL_INTERFACE_FIELDS:
            if opt_field in interface and interface[opt_field] is not None:
                dotted = f"interface.{opt_field}"
                if not isinstance(interface[opt_field], str) or not interface[opt_field].strip():
                    findings.append(
                        _make_finding(
                            code="invalid_openai_interface_field_type",
                            severity="error",
                            host="openai",
                            path=OPENAI_METADATA_RELPATH,
                            line=openai_lines.get(dotted, openai_lines.get("interface", 1)),
                            field=dotted,
                            allowed="non-empty string",
                            message=f"Optional field '{dotted}' must be a non-empty string when present.",
                            action=f"Set '{dotted}' to a non-empty string or omit it.",
                        )
                    )

    # policy section (optional, validated strictly when present)
    if "policy" not in openai_data or openai_data["policy"] is None:
        return

    policy = openai_data["policy"]
    if not isinstance(policy, dict):
        findings.append(
            _make_finding(
                code="invalid_openai_policy_type",
                severity="error",
                host="openai",
                path=OPENAI_METADATA_RELPATH,
                line=openai_lines.get("policy", 1),
                field="policy",
                allowed="mapping",
                message=f"'policy' in '{OPENAI_METADATA_RELPATH}' must be a mapping.",
                action="Define 'policy:' as a YAML mapping.",
            )
        )
        return

    allow_implicit = policy.get("allow_implicit_invocation")
    if "allow_implicit_invocation" in policy and not isinstance(allow_implicit, bool):
        findings.append(
            _make_finding(
                code="invalid_boolean_field",
                severity="error",
                host="openai",
                path=OPENAI_METADATA_RELPATH,
                line=openai_lines.get("policy.allow_implicit_invocation", openai_lines.get("policy")),
                field="policy.allow_implicit_invocation",
                allowed=[True, False],
                message=(
                    "'policy.allow_implicit_invocation' must be a boolean, "
                    f"got {type(allow_implicit).__name__}."
                ),
                action="Set 'policy.allow_implicit_invocation' to unquoted true or false.",
            )
        )

    posture = policy.get("invocation_posture")
    if "invocation_posture" in policy:
        if not isinstance(posture, str) or posture not in OPENAI_INVOCATION_POSTURES:
            findings.append(
                _make_finding(
                    code="invalid_invocation_posture",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.invocation_posture", openai_lines.get("policy")),
                    field="policy.invocation_posture",
                    allowed=list(OPENAI_INVOCATION_POSTURES),
                    message=f"Invalid 'policy.invocation_posture' value {posture!r}.",
                    action=f"Set 'policy.invocation_posture' to one of: {', '.join(OPENAI_INVOCATION_POSTURES)}.",
                )
            )
            posture = None

    if "side_effects" in policy:
        se = policy["side_effects"]
        if not isinstance(se, list) or not all(isinstance(item, str) and bool(item.strip()) for item in se):
            findings.append(
                _make_finding(
                    code="invalid_side_effects_type",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.side_effects", openai_lines.get("policy")),
                    field="policy.side_effects",
                    allowed="list of non-empty strings",
                    message="'policy.side_effects' must be a YAML list of non-empty strings.",
                    action="Set 'policy.side_effects' to '[]' or a list of side-effect strings.",
                )
            )

    for key in policy:
        if key not in OPENAI_POLICY_FIELDS:
            findings.append(
                _make_finding(
                    code="unknown_openai_policy_field",
                    severity="warning",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get(f"policy.{key}", openai_lines.get("policy")),
                    field=f"policy.{key}",
                    allowed=list(OPENAI_POLICY_FIELDS),
                    message=f"Unknown policy field 'policy.{key}' in '{OPENAI_METADATA_RELPATH}'.",
                    action=f"Remove 'policy.{key}' or use one of: {', '.join(OPENAI_POLICY_FIELDS)}.",
                )
            )

    # Validate disable-model-invocation type when --host openai ran without --host anthropic
    if (
        not already_checked_cross_posture
        and fm_data is not None
        and "disable-model-invocation" in fm_data
        and not isinstance(fm_data["disable-model-invocation"], bool)
    ):
        findings.append(
            _make_finding(
                code="invalid_boolean_field",
                severity="error",
                host="openai",
                path="SKILL.md",
                line=fm_lines.get("disable-model-invocation"),
                field="disable-model-invocation",
                allowed=[True, False],
                message=(
                    "Frontmatter 'disable-model-invocation' must be a boolean, "
                    f"got {type(fm_data['disable-model-invocation']).__name__}."
                ),
                action="Set 'disable-model-invocation' to unquoted true or false.",
            )
        )

    # Parity checks with SKILL.md frontmatter
    claude_disabled = bool(fm_data and fm_data.get("disable-model-invocation") is True)

    if posture == "explicit_only":
        if allow_implicit is not False:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.allow_implicit_invocation", openai_lines.get("policy.invocation_posture")),
                    field="policy.allow_implicit_invocation",
                    allowed=False,
                    message="'policy.invocation_posture: explicit_only' requires 'policy.allow_implicit_invocation: false'.",
                    action="Set 'policy.allow_implicit_invocation: false' in agents/openai.yaml.",
                )
            )
        if not claude_disabled:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="all",
                    path="SKILL.md",
                    line=fm_lines.get("disable-model-invocation", 2),
                    field="disable-model-invocation",
                    allowed=True,
                    message="'policy.invocation_posture: explicit_only' requires 'disable-model-invocation: true' in SKILL.md.",
                    action="Add 'disable-model-invocation: true' to SKILL.md frontmatter.",
                )
            )
    elif posture == "selective_implicit":
        if allow_implicit is not True:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.allow_implicit_invocation", openai_lines.get("policy.invocation_posture")),
                    field="policy.allow_implicit_invocation",
                    allowed=True,
                    message="'policy.invocation_posture: selective_implicit' requires 'policy.allow_implicit_invocation: true'.",
                    action="Set 'policy.allow_implicit_invocation: true' or change posture to 'explicit_only'.",
                )
            )
        if claude_disabled:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="all",
                    path="SKILL.md",
                    line=fm_lines.get("disable-model-invocation"),
                    field="disable-model-invocation",
                    allowed=False,
                    message="'policy.invocation_posture: selective_implicit' conflicts with 'disable-model-invocation: true'.",
                    action="Remove 'disable-model-invocation: true' or switch posture to 'explicit_only'.",
                )
            )
    elif posture == "implicit":
        if allow_implicit is False:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="openai",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.allow_implicit_invocation", openai_lines.get("policy.invocation_posture")),
                    field="policy.allow_implicit_invocation",
                    allowed=True,
                    message="'policy.invocation_posture: implicit' conflicts with 'policy.allow_implicit_invocation: false'.",
                    action="Set 'policy.allow_implicit_invocation: true' or switch 'policy.invocation_posture' to 'explicit_only'.",
                )
            )
        if claude_disabled:
            if not (already_checked_cross_posture and allow_implicit is True):
                findings.append(
                    _make_finding(
                        code="posture_conflict",
                        severity="error",
                        host="all",
                        path=OPENAI_METADATA_RELPATH,
                        line=openai_lines.get("policy.invocation_posture", openai_lines.get("policy")),
                        field="policy.invocation_posture",
                        allowed="explicit_only",
                        message=(
                            "SKILL.md sets 'disable-model-invocation: true' but "
                            "agents/openai.yaml sets 'policy.invocation_posture: implicit'."
                        ),
                        action=(
                            "Set 'policy.invocation_posture: explicit_only' and "
                            "'policy.allow_implicit_invocation: false' in agents/openai.yaml, "
                            "or remove 'disable-model-invocation: true'."
                        ),
                    )
                )
    else:
        # invocation_posture omitted: conflict if SKILL.md disables model invocation
        # while OpenAI policy explicitly allows implicit invocation.
        if claude_disabled and allow_implicit is True and not already_checked_cross_posture:
            findings.append(
                _make_finding(
                    code="posture_conflict",
                    severity="error",
                    host="all",
                    path=OPENAI_METADATA_RELPATH,
                    line=openai_lines.get("policy.allow_implicit_invocation", openai_lines.get("policy")),
                    field="policy.allow_implicit_invocation",
                    allowed=False,
                    message=(
                        "SKILL.md sets 'disable-model-invocation: true' but "
                        "agents/openai.yaml sets 'policy.allow_implicit_invocation: true'."
                    ),
                    action=(
                        "Set 'policy.allow_implicit_invocation: false' (and optionally "
                        "'policy.invocation_posture: explicit_only') in agents/openai.yaml, "
                        "or remove 'disable-model-invocation: true'."
                    ),
                )
            )


def _finalize_report(
    skill_dir_real: Path,
    allowed_root: Path,
    host: str,
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    errors = [f for f in findings if f["severity"] == "error"]
    warnings = [f for f in findings if f["severity"] == "warning"]
    has_escaping = any(f["code"] in ESCAPING_ROOT_CODES for f in errors)
    if has_escaping:
        exit_code = EXIT_USAGE_OR_ROOT_ERROR
    elif errors:
        exit_code = EXIT_VALIDATION_ERROR
    else:
        exit_code = EXIT_OK

    return {
        "ok": len(errors) == 0,
        "exit_code": exit_code,
        "host": host,
        "skill_dir": str(skill_dir_real),
        "allowed_root": str(allowed_root),
        "summary": {
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "findings": findings,
    }


def _emit_fatal_error(code: str, path: str, message: str, action: str) -> int:
    envelope = {
        "ok": False,
        "error": {
            "code": code,
            "path": path,
            "message": message,
            "action": action,
        },
    }
    print(json.dumps(envelope, indent=2), file=sys.stderr)
    return EXIT_USAGE_OR_ROOT_ERROR


def _format_human_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    status = "PASS" if report["ok"] else "FAIL"
    summary = report["summary"]
    lines.append(
        f"{status}: {report['skill_dir']} (host={report['host']}, "
        f"errors={summary['errors']}, warnings={summary['warnings']})"
    )
    for finding in report["findings"]:
        loc = finding["path"]
        if "line" in finding:
            loc = f"{loc}:{finding['line']}"
        field_part = f" [{finding['field']}]" if "field" in finding else ""
        lines.append(
            f"  {finding['severity'].upper()} {finding['code']} {loc}{field_part}: {finding['message']}"
        )
        if "allowed" in finding:
            lines.append(f"    allowed: {finding['allowed']}")
        lines.append(f"    action: {finding['action']}")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lint_skill.py",
        description="Validate an Agent Skill directory against portable and host schemas.",
        add_help=True,
    )
    parser.add_argument(
        "skill_dir",
        nargs="?",
        help="Path to the skill directory containing SKILL.md.",
    )
    parser.add_argument(
        "--host",
        choices=VALID_HOSTS,
        default="portable",
        help="Host validation scope (default: portable).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON output.",
    )
    parser.add_argument(
        "--describe-schema",
        nargs="?",
        const="all",
        choices=VALID_HOSTS,
        default=None,
        help="Print machine-readable JSON validation schema and exit 0.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.describe_schema is not None:
        print(json.dumps(describe_schema(args.describe_schema), indent=2))
        return EXIT_OK

    if not args.skill_dir:
        return _emit_fatal_error(
            code="missing_skill_dir_arg",
            path="",
            message="Missing required positional argument: <skill-dir>.",
            action="Run 'lint_skill.py <skill-dir> [--host portable|anthropic|openai|all] [--json]' or '--describe-schema'.",
        )

    target = Path(args.skill_dir)
    if not target.exists():
        return _emit_fatal_error(
            code="skill_dir_not_found",
            path=args.skill_dir,
            message=f"Skill directory '{args.skill_dir}' does not exist.",
            action="Pass the path to an existing skill directory containing SKILL.md.",
        )
    if not target.is_dir():
        return _emit_fatal_error(
            code="skill_dir_not_directory",
            path=args.skill_dir,
            message=f"Target '{args.skill_dir}' is not a directory.",
            action="Pass the skill directory itself rather than a single file.",
        )
    if not os.access(target, os.R_OK | os.X_OK):
        return _emit_fatal_error(
            code="skill_dir_unreadable",
            path=args.skill_dir,
            message=f"Skill directory '{args.skill_dir}' is not readable.",
            action="Grant read and traverse permissions on the skill directory.",
        )

    report = lint_skill(target, host=args.host)
    if args.json_output:
        print(json.dumps(report, indent=2))
    else:
        print(_format_human_report(report))
    return int(report["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
