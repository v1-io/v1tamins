#!/usr/bin/env python3
"""Stdlib-only Agent Skill inspector, scaffolder, and paired-metadata mutator.

Provides deterministic write-path parity alongside sibling `lint_skill.py`:
  - `inspect`: read current frontmatter, agents/openai.yaml, raw-byte SHA-256 digests, and lint status
  - `init`: deterministically scaffold a new skill (SKILL.md + optional agents/openai.yaml)
  - `upsert-metadata`: update SKILL.md frontmatter and/or agents/openai.yaml while preserving
    the SKILL.md body bytes verbatim, keeping cross-host posture fields in lockstep, and enforcing
    optimistic concurrency via `expected_digests` under a per-skill advisory lock
  - `--describe-schema`: print the live write-mode JSON schema derived from `lint_skill.py`

Exit codes:
  0  Success (or --describe-schema)
  1  Validation, schema, posture parity, or optimistic-concurrency conflict error
  2  CLI usage, missing/unreadable path, or path-containment error
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from typing import Any, Callable, Iterator


SCHEMA_VERSION = "2.0"
EXIT_OK = 0
EXIT_VALIDATION_OR_CONFLICT = 1
EXIT_USAGE_OR_ROOT_ERROR = 2

OPERATIONS = ("inspect", "init", "upsert-metadata")
REQUEST_INPUT_MODES = ("file_path", "stdin_dash", "inline_json")

INIT_ALLOWED_KEYS = frozenset({
    "name",
    "description",
    "body",
    "frontmatter",
    "openai",
    "invocation_posture",
    "side_effects",
})
UPSERT_ALLOWED_KEYS = frozenset({
    "frontmatter",
    "unset_frontmatter",
    "openai",
    "invocation_posture",
    "side_effects",
    "expected_digests",
})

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
    "invalid_dependency": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "Missing, linked, or invalid sibling lint_skill.py."},
    "io_error": {"exit_code": EXIT_USAGE_OR_ROOT_ERROR, "summary": "File read, lock, or atomic write failed."},
    "target_already_exists": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "init refuses to overwrite an existing skill file."},
    "conflict_digest_mismatch": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "On-disk SHA-256 digest does not match expected_digests (optimistic concurrency conflict)."},
    "invalid_payload": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Request payload violates schema, unknown-key, or field type requirements."},
    "posture_parity_conflict": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Requested invocation_posture conflicts with disable-model-invocation, allow_implicit_invocation, or side_effects."},
    "validation_failed": {"exit_code": EXIT_VALIDATION_OR_CONFLICT, "summary": "Staged or written skill failed lint_skill.py validation."},
}

# YAML 1.1 + 1.2 reserved scalars (covers Ruby Psych + Python parsers)
_YAML_SPECIAL_SCALARS = frozenset({
    "", "true", "false", "null", "~", "yes", "no", "on", "off", "y", "n",
    ".nan", ".inf", "+.inf", "-.inf",
})
_YAML_NUMBER_RE = re.compile(
    r"^(?:[+-]?(?:0[0-7_]*|0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|[1-9][0-9_]*)"
    r"(?:\.[0-9_]+)?(?:[eE][+-]?[0-9_]+)?|[+-]?\.[0-9_]+|[0-9]+(?::[0-5]?[0-9])+)$"
)
_YAML_DATE_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}(?:[Tt ]\d{1,2}:\d{2}:\d{2}.*)?$")
_YAML_SAFE_BARE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._/+-]*$")
_YAML_LEADING_INDICATOR = frozenset("#-?:,*&!|>'\"%@`[]{}")


def _load_lint_module():
    """Load sibling lint_skill.py without writing __pycache__ bytecode on cold runs."""
    lint_path = Path(__file__).resolve().with_name("lint_skill.py")
    prev_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        if lint_path.is_symlink() or not lint_path.is_file():
            raise ImportError("Missing or linked dependency")
        spec = importlib.util.spec_from_file_location("v1_skilling_it_lint_skill", lint_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load sibling lint_skill.py at {lint_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not module.OPENAI_METADATA_RELPATH or not callable(module.lint_skill) or not callable(module._finalize_report):
            raise ImportError("Incomplete skill linter")
        return module
    except (Exception, SystemExit):
        print(json.dumps({"ok": False, "error": {
            "code": "invalid_dependency", "path": str(lint_path),
            "message": "Missing, linked, or invalid sibling lint_skill.py.",
            "action": "Use an intact copy of the selected package.",
        }}), file=sys.stderr)
        raise SystemExit(EXIT_USAGE_OR_ROOT_ERROR) from None
    finally:
        sys.dont_write_bytecode = prev_dont_write


lint_mod = _load_lint_module()
DIGEST_PATHS = ("SKILL.md", lint_mod.OPENAI_METADATA_RELPATH)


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


class _JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises OpsError instead of emitting prose to stderr."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise OpsError(
            "invalid_argument",
            "<cli>",
            message,
            "Run 'skill_ops.py --help' or 'skill_ops.py --describe-schema'.",
            exit_code=EXIT_USAGE_OR_ROOT_ERROR,
        )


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
                "required_keys": list(DIGEST_PATHS),
                "nullable_keys": [lint_mod.OPENAI_METADATA_RELPATH],
                "hash_algorithm": "sha256_raw_bytes",
                "serialized_lock": "per_skill_flock",
                "description": (
                    "For dry run and apply, copy the complete 'digests' object from inspect. "
                    "Each value is a 64-character lowercase SHA-256 hex digest of the raw file "
                    "bytes, with null for an absent adapter. Both files are checked under the "
                    "skill lock. Drift fails with 'conflict_digest_mismatch'."
                ),
            },
            "dry_run": {
                "flag": "--dry-run",
                "description": (
                    "Runs the same full destination-aware validation as apply and returns the "
                    "receipt without modifying disk."
                ),
            },
            "idempotent_upsert": {
                "applies_to": ["upsert-metadata"],
                "description": "No-op updates return ok=true with changed_paths=[] and current raw-byte digests.",
            },
            "atomic_writes": True,
            "atomic_write_scope": "per file, with rollback on handled errors, no multi-file transaction",
            "no_overwrite_init": True,
            "pre_commit_full_lint": True,
            "preserve_skill_body_bytes_on_upsert": True,
            "preserve_file_mode": True,
            "posture_parity": POSTURE_PARITY_RULES,
        },
        "payload_schemas": {
            "init": {
                "required": ["description"],
                "allowed_keys": sorted(INIT_ALLOWED_KEYS),
                "notes": (
                    "'name' defaults to the target directory basename and must match it. "
                    "The default OpenAI adapter uses v1tamins invocation_posture and requires "
                    "interface.{display_name, short_description, default_prompt}. Supply a host-only "
                    "policy to opt out of project fields or use --host portable for no adapter."
                ),
            },
            "upsert-metadata": {
                "required": ["expected_digests"],
                "allowed_keys": sorted(UPSERT_ALLOWED_KEYS),
                "notes": (
                    "Merges provided frontmatter and openai keys into existing files, preserves "
                    "the SKILL.md body bytes verbatim (including CRLF), and synchronizes "
                    "invocation_posture parity between SKILL.md and agents/openai.yaml. Unknown "
                    "top-level keys fail closed."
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


def _default_new_file_mode() -> int:
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def _deepest_existing_dir(path: Path) -> Path:
    cur = path
    while not cur.is_dir() and cur != cur.parent:
        cur = cur.parent
    return cur


@contextmanager
def _skill_lock(skill_dir: Path) -> Iterator[None]:
    """Serialize cooperating writers on the target directory inode itself (POSIX) or shared lock file (Windows).

    Locking the directory file descriptor directly with O_RDONLY + flock avoids lock-file
    permission conflicts across OS accounts, works identically across differing TMPDIR values
    and case-insensitive macOS spellings (same directory inode), and creates zero stray files.
    """
    if os.name == "posix":
        import fcntl  # Lazy import so Windows read-only commands never fail on startup

        lock_dir = _deepest_existing_dir(skill_dir)
        try:
            fd = os.open(str(lock_dir), os.O_RDONLY)
        except OSError as exc:
            raise OpsError(
                "io_error",
                str(lock_dir),
                f"Could not open directory '{lock_dir}' for locking: {exc}",
                "Ensure the target skill directory (or its parent) is readable.",
            ) from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        except OSError as exc:
            raise OpsError(
                "io_error",
                str(lock_dir),
                f"Could not acquire lock for '{skill_dir}': {exc}",
                "Retry once concurrent file operations finish.",
            ) from exc
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)
    else:
        import msvcrt

        norm_key = os.path.normcase(str(skill_dir)).lower()
        lock_key = hashlib.sha256(norm_key.encode("utf-8")).hexdigest()[:24]
        base_dir = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())
        lock_path = base_dir / f"v1-skill-ops-{lock_key}.lock"
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        except OSError as exc:
            raise OpsError(
                "io_error",
                str(lock_path),
                f"Could not open lock file '{lock_path}': {exc}",
                "Ensure lock directory is writable.",
            ) from exc
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            yield
        except OSError as exc:
            raise OpsError(
                "io_error",
                str(lock_path),
                f"Could not acquire lock for '{skill_dir}': {exc}",
                "Retry once concurrent file operations finish.",
            ) from exc
        finally:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            os.close(fd)


def _detect_lexical_package_root(abs_skill: Path) -> Path:
    """Detect package root from the lexical (unresolved) path before following target symlinks."""
    if abs_skill.parent.name == "skills":
        candidate_plugin = abs_skill.parent.parent
        if (
            (candidate_plugin / ".claude-plugin").is_dir()
            or (candidate_plugin / ".codex-plugin").is_dir()
            or (candidate_plugin / "plugin.json").is_file()
        ):
            return Path(os.path.realpath(candidate_plugin))
    return Path(os.path.realpath(abs_skill.parent)) / abs_skill.name


def _resolve_root_and_skill_dir(
    skill_dir_arg: str,
    root_arg: str | None,
    *,
    must_exist: bool,
) -> tuple[Path, Path]:
    """Establish the authorized root BEFORE resolving target symlinks and verify containment."""
    raw_skill = Path(skill_dir_arg)
    if ".." in raw_skill.parts:
        raise OpsError(
            "path_escapes_root",
            skill_dir_arg,
            f"Path '{skill_dir_arg}' contains '..' traversal segments.",
            "Pass a normalized skill directory path without '..' segments.",
        )

    abs_skill = raw_skill if raw_skill.is_absolute() else (Path.cwd() / raw_skill)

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
        # Establish package boundary from the lexical path before resolving symlinks on target
        allowed_root = _detect_lexical_package_root(abs_skill)

    # Reject symlinked skill_dir or any symlinked parent inside allowed_root that escapes it
    if abs_skill.is_symlink():
        resolved_target = Path(os.path.realpath(abs_skill))
        if not lint_mod._is_within(resolved_target, allowed_root):
            raise OpsError(
                "path_escapes_root",
                skill_dir_arg,
                f"Skill path '{skill_dir_arg}' is a symlink resolving outside '{allowed_root}'.",
                "Use a canonical directory inside the authorized package or pass an explicit --root.",
            )

    if must_exist:
        if not abs_skill.exists():
            raise OpsError(
                "path_not_found",
                skill_dir_arg,
                f"Skill directory '{skill_dir_arg}' does not exist.",
                "Pass an existing skill directory or use 'init' to scaffold a new one.",
            )
        if not abs_skill.is_dir():
            raise OpsError(
                "path_not_directory",
                skill_dir_arg,
                f"Target '{skill_dir_arg}' is not a directory.",
                "Pass the skill directory containing SKILL.md.",
            )
        skill_dir_real = Path(os.path.realpath(abs_skill))
    else:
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

    if not lint_mod._is_within(skill_dir_real, allowed_root):
        raise OpsError(
            "path_escapes_root",
            skill_dir_arg,
            f"Resolved skill directory '{skill_dir_real}' escapes allowed root '{allowed_root}'.",
            "Pass a skill directory inside --root or adjust --root to the authorized Canonical Source.",
        )

    return skill_dir_real, allowed_root


def _check_regular_contained(path: Path, allowed_root: Path, *, allow_missing: bool) -> None:
    """Verify every existing ancestor inside allowed_root and the file itself are safe & contained."""
    # Check existing ancestors up to allowed_root for symlinks
    cur = path.parent
    while cur != cur.parent and lint_mod._is_within(cur, allowed_root):
        if cur.is_symlink():
            raise OpsError(
                "path_escapes_root",
                str(cur),
                f"Parent directory '{cur}' is a symlink.",
                "Replace symlinked subdirectories with real directories inside the skill root.",
            )
        if cur == allowed_root:
            break
        cur = cur.parent

    if path.parent.exists():
        parent_real = Path(os.path.realpath(path.parent))
        if not lint_mod._is_within(parent_real, allowed_root):
            raise OpsError(
                "path_escapes_root",
                str(path.parent),
                f"Parent directory '{path.parent}' resolves outside '{allowed_root}'.",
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


def _validate_allowed_keys(
    payload: dict[str, Any],
    allowed_keys: frozenset[str],
    operation: str,
    skill_dir: Path,
) -> None:
    unknown = sorted(k for k in payload if k not in allowed_keys)
    if unknown:
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            f"Unknown payload key(s) for '{operation}': {', '.join(unknown)}.",
            f"Use only allowed keys: {', '.join(sorted(allowed_keys))}.",
            details={"unknown_keys": unknown, "allowed_keys": sorted(allowed_keys)},
        )


def _validate_openai_patch_types(openai_patch: Any, openai_path: Path) -> None:
    """Reject malformed openai patch structures before merging so existing policy cannot be erased."""
    if not isinstance(openai_patch, dict):
        raise OpsError(
            "invalid_payload",
            str(openai_path),
            f"'openai' must be a JSON object, got {type(openai_patch).__name__}.",
            "Provide {'interface': {...}, 'policy': {...}} matching --describe-schema.",
        )
    if "interface" in openai_patch:
        iface = openai_patch["interface"]
        if not isinstance(iface, dict):
            raise OpsError(
                "invalid_payload",
                str(openai_path),
                f"'openai.interface' must be a JSON object, got {type(iface).__name__}.",
                "Pass a mapping of interface strings (display_name, short_description, default_prompt).",
            )
        for k, v in iface.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise OpsError(
                    "invalid_payload",
                    str(openai_path),
                    f"'openai.interface.{k}' must be a string, got {type(v).__name__}.",
                    "Set each openai.interface field to a string.",
                )
    if "policy" in openai_patch:
        pol = openai_patch["policy"]
        if not isinstance(pol, dict):
            raise OpsError(
                "invalid_payload",
                str(openai_path),
                f"'openai.policy' must be a JSON object, got {type(pol).__name__}.",
                "Pass a mapping with keys allow_implicit_invocation, invocation_posture, side_effects.",
            )
        if "allow_implicit_invocation" in pol and not isinstance(pol["allow_implicit_invocation"], bool):
            raise OpsError(
                "invalid_payload",
                str(openai_path),
                f"'openai.policy.allow_implicit_invocation' must be a boolean, got {type(pol['allow_implicit_invocation']).__name__}.",
                "Pass true or false.",
            )
        if "invocation_posture" in pol and not isinstance(pol["invocation_posture"], str):
            raise OpsError(
                "invalid_payload",
                str(openai_path),
                f"'openai.policy.invocation_posture' must be a string, got {type(pol['invocation_posture']).__name__}.",
                f"Choose one of: {', '.join(POSTURE_PARITY_RULES.keys())}.",
            )
        if "side_effects" in pol:
            se = pol["side_effects"]
            if not isinstance(se, list) or not all(isinstance(x, str) and x.strip() for x in se):
                raise OpsError(
                    "invalid_payload",
                    str(openai_path),
                    "'openai.policy.side_effects' must be a list of non-empty strings.",
                    "Pass an array of side-effect strings (or [] for none).",
                )
    if "dependencies" in openai_patch and not isinstance(openai_patch["dependencies"], dict):
        raise OpsError(
            "invalid_payload",
            str(openai_path),
            f"'openai.dependencies' must be a JSON object, got {type(openai_patch['dependencies']).__name__}.",
            "Pass a mapping such as {'tools': [...]} or omit 'dependencies'.",
        )


def _has_yaml_control_or_break(value: str) -> bool:
    for ch in value:
        code = ord(ch)
        if code < 0x20 or 0x7F <= code <= 0x9F or code in (0x2028, 0x2029):
            return True
    return False


def _yaml_double_quote(value: str) -> str:
    """Escape a string as a double-quoted YAML 1.2 scalar safe for both Python and Ruby Psych."""
    out: list[str] = ['"']
    for ch in value:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif code < 0x20 or 0x7F <= code <= 0x9F or code in (0x2028, 0x2029):
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _needs_yaml_quotes(value: str) -> bool:
    if not value:
        return True
    if _has_yaml_control_or_break(value):
        return True
    if value != value.strip():
        return True
    if value[0] in _YAML_LEADING_INDICATOR:
        return True
    if value.lower() in _YAML_SPECIAL_SCALARS:
        return True
    if _YAML_NUMBER_RE.match(value) or _YAML_DATE_RE.match(value):
        return True
    if not _YAML_SAFE_BARE_RE.match(value):
        return True
    return False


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
            "Use strings, booleans, numbers, lists, or mappings.",
        )
    if force_quote_str or _needs_yaml_quotes(value):
        return _yaml_double_quote(value)
    return value


def _format_yaml_key(key: Any, *, force_quote: bool = False) -> str:
    s = str(key)
    if force_quote or _needs_yaml_quotes(s):
        return _yaml_double_quote(s)
    return s


def _render_yaml_node(
    key: str,
    value: Any,
    *,
    indent: int = 0,
    force_quote_str: bool = False,
    force_quote_keys: bool = False,
    allow_plain_prose: bool = False,
) -> list[str]:
    """Recursively serialize any YAML scalar, list, or mapping safely for both Python & Ruby."""
    pad = " " * indent
    rendered_key = _format_yaml_key(key, force_quote=force_quote_keys)

    if isinstance(value, dict):
        if not value:
            return [f"{pad}{rendered_key}: {{}}"]
        lines = [f"{pad}{rendered_key}:"]
        for sub_k, sub_v in value.items():
            lines.extend(
                _render_yaml_node(
                    str(sub_k),
                    sub_v,
                    indent=indent + 2,
                    force_quote_str=force_quote_str,
                    force_quote_keys=force_quote_keys,
                )
            )
        return lines

    if isinstance(value, list):
        if not value:
            return [f"{pad}{rendered_key}: []"]
        lines = [f"{pad}{rendered_key}:"]
        for item in value:
            if isinstance(item, dict):
                if not item:
                    lines.append(f"{pad}  - {{}}")
                else:
                    first = True
                    for sub_k, sub_v in item.items():
                        sub_lines = _render_yaml_node(
                            str(sub_k),
                            sub_v,
                            indent=indent + 4,
                            force_quote_str=force_quote_str,
                            force_quote_keys=force_quote_keys,
                        )
                        if first:
                            # Replace leading indent+4 with indent+2 + "- "
                            lines.append(f"{pad}  - " + sub_lines[0][indent + 4 :])
                            lines.extend(sub_lines[1:])
                            first = False
                        else:
                            lines.extend(sub_lines)
            elif isinstance(item, list):
                lines.append(f"{pad}  - {json.dumps(item, ensure_ascii=False)}")
            else:
                lines.append(f"{pad}  - {_format_yaml_scalar(item, force_quote_str=force_quote_str)}")
        return lines

    if allow_plain_prose and isinstance(value, str):
        needs_quote = (
            not value
            or _has_yaml_control_or_break(value)
            or value != value.strip()
            or ": " in value
            or value.endswith(":")
            or " #" in value
            or value[0] in _YAML_LEADING_INDICATOR
            or value.lower() in _YAML_SPECIAL_SCALARS
            or bool(_YAML_NUMBER_RE.match(value))
            or bool(_YAML_DATE_RE.match(value))
        )
        rendered = _yaml_double_quote(value) if needs_quote else value
        return [f"{pad}{rendered_key}: {rendered}"]

    return [f"{pad}{rendered_key}: {_format_yaml_scalar(value, force_quote_str=force_quote_str)}"]


def render_frontmatter(fm_data: dict[str, Any], *, newline: str = "\n") -> str:
    """Serialize SKILL.md YAML frontmatter deterministically, safe for Python and Ruby Psych."""
    preferred_order = (
        list(lint_mod.PORTABLE_REQUIRED_FIELDS)
        + list(lint_mod.PORTABLE_OPTIONAL_FIELDS)
        + [f for f in lint_mod.ANTHROPIC_FRONTMATTER_FIELDS if f not in lint_mod.PORTABLE_ALL_FIELDS]
    )
    ordered_keys = [k for k in preferred_order if k in fm_data]
    remaining_keys = sorted(k for k in fm_data if k not in ordered_keys)

    lines = ["---"]
    for key in ordered_keys + remaining_keys:
        val = fm_data[key]
        if key == "metadata" and isinstance(val, dict):
            lines.extend(_render_yaml_node(key, val, indent=0, force_quote_str=True, force_quote_keys=True))
        elif key == "description":
            lines.extend(_render_yaml_node(key, val, indent=0, allow_plain_prose=True))
        else:
            lines.extend(_render_yaml_node(key, val, indent=0))
    lines.append("---")
    return newline.join(lines) + newline


def render_openai_yaml(openai_data: dict[str, Any], *, newline: str = "\n") -> str:
    """Serialize agents/openai.yaml deterministically without dropping any key or nested list."""
    lines: list[str] = []

    if "interface" in openai_data:
        interface = openai_data["interface"]
        if not isinstance(interface, dict):
            raise OpsError(
                "invalid_payload",
                lint_mod.OPENAI_METADATA_RELPATH,
                f"Cannot serialize non-mapping 'interface' ({type(interface).__name__}).",
                "Set 'openai.interface' to a JSON object.",
            )
        lines.append("interface:")
        iface_order = (
            list(lint_mod.OPENAI_REQUIRED_INTERFACE_FIELDS)
            + list(lint_mod.OPENAI_OPTIONAL_INTERFACE_FIELDS)
        )
        keys = [k for k in iface_order if k in interface] + sorted(
            k for k in interface if k not in iface_order
        )
        for key in keys:
            lines.extend(_render_yaml_node(key, interface[key], indent=2, force_quote_str=True))

    if "policy" in openai_data:
        policy = openai_data["policy"]
        if not isinstance(policy, dict):
            raise OpsError(
                "invalid_payload",
                lint_mod.OPENAI_METADATA_RELPATH,
                f"Cannot serialize non-mapping 'policy' ({type(policy).__name__}).",
                "Set 'openai.policy' to a JSON object.",
            )
        if lines:
            lines.append("")
        lines.append("policy:")
        policy_order = list(lint_mod.OPENAI_POLICY_FIELDS)
        keys = [k for k in policy_order if k in policy] + sorted(
            k for k in policy if k not in policy_order
        )
        for key in keys:
            lines.extend(_render_yaml_node(key, policy[key], indent=2))

    for extra_key in sorted(k for k in openai_data if k not in ("interface", "policy")):
        if lines:
            lines.append("")
        lines.extend(_render_yaml_node(extra_key, openai_data[extra_key], indent=0))

    return newline.join(lines) + newline


def _split_frontmatter_bytes(raw: bytes, *, path_label: str = "SKILL.md") -> tuple[str | None, bytes, int, str]:
    """Return (frontmatter_text, exact_body_bytes, start_line, detected_newline)."""
    detected_nl = "\r\n" if b"\r\n" in raw else "\n"
    raw_lines = raw.splitlines(keepends=True)
    if not raw_lines or not re.fullmatch(rb"---[ \t]*\r?\n?", raw_lines[0]):
        return None, raw, 1, detected_nl
    for idx in range(1, len(raw_lines)):
        if re.fullmatch(rb"---[ \t]*\r?\n?", raw_lines[idx]):
            fm_bytes = b"".join(raw_lines[1:idx])
            body_bytes = b"".join(raw_lines[idx + 1 :])
            try:
                fm_text = fm_bytes.decode("utf-8").replace("\r\n", "\n")
            except UnicodeDecodeError as exc:
                raise OpsError(
                    "validation_failed",
                    path_label,
                    f"SKILL.md frontmatter is not valid UTF-8: {exc}",
                    "Ensure SKILL.md is valid UTF-8 before running skill_ops.",
                ) from exc
            return fm_text, body_bytes, 2, detected_nl
    return None, raw, 1, detected_nl


def _apply_posture_parity(
    fm_data: dict[str, Any],
    openai_data: dict[str, Any] | None,
    *,
    requested_posture: Any,
    requested_side_effects: Any,
    explicit_dmi_in_request: bool,
    explicit_allow_in_request: bool,
    host: str,
    skill_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Synchronize cross-host invocation posture across SKILL.md and agents/openai.yaml."""
    fm = dict(fm_data)
    oa = None if openai_data is None else {
        k: (dict(v) if isinstance(v, dict) else v) for k, v in openai_data.items()
    }

    if requested_posture is not None and not isinstance(requested_posture, str):
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            f"'invocation_posture' must be a string, got {type(requested_posture).__name__}.",
            f"Choose one of: {', '.join(POSTURE_PARITY_RULES.keys())}.",
        )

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

    # Require agents/openai.yaml (or enough interface data to create it) ONLY when the
    # request actually asks to persist OpenAI posture/side_effects (not on frontmatter-only
    # updates to a valid portable skill under default --host all).
    if oa is None and (requested_side_effects is not None or requested_posture is not None):
        raise OpsError(
            "invalid_payload",
            str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
            "agents/openai.yaml does not exist yet, so OpenAI posture/side_effects cannot be persisted without interface metadata.",
            "Include openai.interface.{display_name, short_description, default_prompt} in the request to create agents/openai.yaml, or omit OpenAI policy fields.",
        )

    if oa is not None and "policy" in oa and oa["policy"] is not None and not isinstance(oa["policy"], dict):
        raise OpsError(
            "validation_failed",
            str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
            f"Existing agents/openai.yaml 'policy' must be a YAML mapping, got {type(oa['policy']).__name__}.",
            "Repair 'policy:' in agents/openai.yaml to be a mapping before updating posture or side effects.",
        )

    if requested_side_effects is not None and oa is not None:
        policy = dict(oa.get("policy") or {})
        policy["side_effects"] = list(requested_side_effects)
        oa["policy"] = policy

    posture: str | None = requested_posture
    if posture is None and oa is not None:
        pol = oa.get("policy")
        if isinstance(pol, dict) and "invocation_posture" in pol:
            if not isinstance(pol["invocation_posture"], str):
                raise OpsError(
                    "invalid_payload",
                    str(skill_dir / lint_mod.OPENAI_METADATA_RELPATH),
                    f"policy.invocation_posture must be a string, got {type(pol['invocation_posture']).__name__}.",
                    f"Choose one of: {', '.join(POSTURE_PARITY_RULES.keys())}.",
                )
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


def _validate_links_in_text(
    md_text: str,
    md_virtual_path: Path,
    skill_dir: Path,
    allowed_root: Path,
    findings: list[dict[str, Any]],
    *,
    overlaid_paths: set[Path],
) -> set[Path]:
    """Destination-aware link validator matching lint_skill._validate_links_in_file without touching disk."""
    rel_src = lint_mod._rel_display(md_virtual_path, skill_dir)
    resolved_targets: set[Path] = set()
    for line_no, raw_target in lint_mod._iter_markdown_links(md_text):
        target = raw_target.strip()
        if not target or target.startswith("#"):
            continue
        if target.lower().startswith("file:"):
            findings.append(
                lint_mod._make_finding(
                    code="file_uri_link",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Link '{raw_target}' uses a file: URI.",
                    action="Replace the file: URI with a package-relative path.",
                )
            )
            continue
        if lint_mod.SCHEME_RE.match(target):
            continue
        path_part = target.split("#", 1)[0].strip()
        if not path_part:
            continue
        if os.path.isabs(path_part):
            findings.append(
                lint_mod._make_finding(
                    code="link_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Link '{path_part}' uses an absolute path outside the allowed root.",
                    action="Replace the absolute path with a relative path inside the skill or plugin package.",
                )
            )
            continue

        candidate = Path(os.path.normpath(os.path.join(str(md_virtual_path.parent), path_part)))
        if not lint_mod._is_within(candidate, allowed_root):
            findings.append(
                lint_mod._make_finding(
                    code="link_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Link '{raw_target}' resolves outside allowed root '{allowed_root}'.",
                    action="Keep all local references within the skill or plugin package root.",
                )
            )
            continue

        if candidate in overlaid_paths:
            resolved_targets.add(candidate)
            continue

        if not candidate.exists() and not candidate.is_symlink():
            findings.append(
                lint_mod._make_finding(
                    code="broken_local_link",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Local link target '{raw_target}' does not exist.",
                    action="Fix the link target or create the missing bundled resource.",
                )
            )
            continue

        real_target = Path(os.path.realpath(candidate))
        if not lint_mod._is_within(real_target, allowed_root):
            findings.append(
                lint_mod._make_finding(
                    code="link_escapes_root",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Link target '{raw_target}' resolves via symlink outside '{allowed_root}'.",
                    action="Replace escaping symlink with a bundled file inside the package.",
                )
            )
            continue
        if not real_target.exists():
            findings.append(
                lint_mod._make_finding(
                    code="broken_local_link",
                    severity="error",
                    host="portable",
                    path=rel_src,
                    line=line_no,
                    message=f"Symlink link target '{raw_target}' is broken.",
                    action="Fix or remove the broken symlink.",
                )
            )
            continue
        resolved_targets.add(real_target)
    return resolved_targets


def _validate_candidate_full(
    *,
    skill_dir: Path,
    allowed_root: Path,
    host: str,
    candidate_skill_text: str,
    candidate_openai_text: str | None,
) -> dict[str, Any]:
    """Run full lint_skill-equivalent validation in memory overlaid on destination package layout.

    Guarantees dry-run and pre-commit apply enforce the exact same checks (metadata, host
    parity, symlinks, link resolution against destination package, multi-hop references, and
    body line advisory).
    """
    findings: list[dict[str, Any]] = []
    if skill_dir.is_dir():
        lint_mod._scan_symlinks(skill_dir, allowed_root, findings)

    fm_text, body_text, fm_start = lint_mod._extract_frontmatter(candidate_skill_text)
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

    lint_mod._validate_portable_frontmatter(fm_data, fm_lines, skill_dir.name, host, findings)

    body_lines = len(body_text.splitlines())
    if body_lines > lint_mod.BODY_ADVISORY_MAX_LINES:
        findings.append(
            lint_mod._make_finding(
                code="body_line_count_advisory",
                severity="warning",
                host="portable",
                path="SKILL.md",
                message=(
                    f"SKILL.md body has {body_lines} lines (advisory target is <= "
                    f"{lint_mod.BODY_ADVISORY_MAX_LINES} lines)."
                ),
                allowed=f"<= {lint_mod.BODY_ADVISORY_MAX_LINES} lines (advisory)",
                action="Move detailed conditional procedures to directly linked files under references/.",
            )
        )

    overlaid = {skill_dir / "SKILL.md"}
    if candidate_openai_text is not None:
        overlaid.add(skill_dir / lint_mod.OPENAI_METADATA_RELPATH)

    skill_md_targets = _validate_links_in_text(
        candidate_skill_text,
        skill_dir / "SKILL.md",
        skill_dir,
        allowed_root,
        findings,
        overlaid_paths=overlaid,
    )

    refs_dir = skill_dir / "references"
    if refs_dir.is_dir() and not refs_dir.is_symlink():
        direct_ref_targets = {
            t for t in skill_md_targets if lint_mod._is_within(t, refs_dir)
        }
        for ref_md in sorted(refs_dir.rglob("*.md")):
            if ref_md.is_symlink():
                continue
            ref_real = Path(os.path.realpath(ref_md))
            if not lint_mod._is_within(ref_real, allowed_root):
                continue
            try:
                ref_text = ref_real.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                findings.append(
                    lint_mod._make_finding(
                        code="unreadable_file",
                        severity="error",
                        host="portable",
                        path=lint_mod._rel_display(ref_real, skill_dir),
                        message=f"Could not read '{lint_mod._rel_display(ref_real, skill_dir)}' as UTF-8 ({type(exc).__name__}).",
                        action="Ensure the file is readable UTF-8 text.",
                    )
                )
                continue
            ref_targets = _validate_links_in_text(
                ref_text,
                ref_real,
                skill_dir,
                allowed_root,
                findings,
                overlaid_paths=overlaid,
            )
            for target in sorted(ref_targets):
                if target != ref_real and lint_mod._is_within(target, refs_dir) and target not in direct_ref_targets:
                    findings.append(
                        lint_mod._make_finding(
                            code="multi_hop_reference_chain",
                            severity="warning",
                            host="portable",
                            path=lint_mod._rel_display(ref_real, skill_dir),
                            message=(
                                f"Reference '{lint_mod._rel_display(ref_real, skill_dir)}' links to "
                                f"'{lint_mod._rel_display(target, skill_dir)}', which is not linked directly from SKILL.md."
                            ),
                            action=(
                                f"Link '{lint_mod._rel_display(target, skill_dir)}' directly from SKILL.md "
                                "with its load condition."
                            ),
                        )
                    )

    openai_data: dict[str, Any] | None = None
    openai_lines: dict[str, int] = {}
    openai_exists = candidate_openai_text is not None
    if candidate_openai_text is not None:
        try:
            openai_data, openai_lines = lint_mod.parse_yaml(candidate_openai_text, start_line=1)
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

    return lint_mod._finalize_report(skill_dir, allowed_root, host, findings)


def _atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    mode: int | None = None,
    exclusive: bool = False,
    on_published: Callable[[Path], None] | None = None,
) -> None:
    """Write bytes atomically via temp sibling, invoking on_published immediately upon target creation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        if path.exists() and not path.is_symlink():
            mode = stat.S_IMODE(os.stat(path).st_mode)
        else:
            mode = _default_new_file_mode()

    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(path.parent),
            prefix=f".{path.name}.skill-ops-",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, mode)
        if exclusive:
            try:
                os.link(tmp_name, path)
            except FileExistsError as exc:
                raise OpsError(
                    "target_already_exists",
                    str(path),
                    f"Target '{path}' was created concurrently before init could commit.",
                    "Use 'upsert-metadata' to update an existing skill or pick a new directory.",
                ) from exc
            if on_published is not None:
                on_published(path)
            os.unlink(tmp_name)
            tmp_name = None
        else:
            os.replace(tmp_name, path)
            tmp_name = None
            if on_published is not None:
                on_published(path)
    except OpsError:
        raise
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

    skill_bytes = skill_md_path.read_bytes()
    fm_data: dict[str, Any] | None = None
    try:
        fm_text, _body_bytes, fm_start, _nl = _split_frontmatter_bytes(skill_bytes, path_label=str(skill_md_path))
        if fm_text is not None:
            parsed_fm = lint_mod.parse_yaml(fm_text, start_line=fm_start)[0]
            fm_data = parsed_fm if isinstance(parsed_fm, dict) else None
    except (OpsError, lint_mod.YamlParseError, UnicodeDecodeError):
        fm_data = None

    openai_data: dict[str, Any] | None = None
    openai_digest: str | None = None
    if openai_path.exists():
        openai_bytes = openai_path.read_bytes()
        openai_digest = _sha256_bytes(openai_bytes)
        try:
            openai_data = lint_mod.parse_yaml(openai_bytes.decode("utf-8").replace("\r\n", "\n"), start_line=1)[0]
        except (lint_mod.YamlParseError, UnicodeDecodeError):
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
            "SKILL.md": _sha256_bytes(skill_bytes),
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
    _validate_allowed_keys(payload, INIT_ALLOWED_KEYS, "init", skill_dir)

    skill_md_path = skill_dir / "SKILL.md"
    openai_path = skill_dir / lint_mod.OPENAI_METADATA_RELPATH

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
        if openai_payload is not None:
            _validate_openai_patch_types(openai_payload, openai_path)
        openai_data = {
            k: (dict(v) if isinstance(v, dict) else v)
            for k, v in (openai_payload or {}).items()
        }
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
        host=host,
        skill_dir=skill_dir,
    )

    skill_md_text = render_frontmatter(fm_data) + body
    skill_md_bytes = skill_md_text.encode("utf-8")
    openai_text = render_openai_yaml(openai_data) if openai_data is not None else None
    openai_bytes = openai_text.encode("utf-8") if openai_text is not None else None

    changed_paths = ["SKILL.md"]
    if openai_bytes is not None:
        changed_paths.append(lint_mod.OPENAI_METADATA_RELPATH)

    with _skill_lock(skill_dir):
        # Preflight BOTH destinations under lock before touching anything
        _check_regular_contained(skill_md_path, allowed_root, allow_missing=True)
        if openai_bytes is not None:
            _check_regular_contained(openai_path, allowed_root, allow_missing=True)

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

        # Destination-aware full validation (supports sibling links and bundled refs)
        stage_report = _validate_candidate_full(
            skill_dir=skill_dir,
            allowed_root=allowed_root,
            host=host,
            candidate_skill_text=skill_md_text,
            candidate_openai_text=openai_text,
        )
        if not stage_report["ok"]:
            raise OpsError(
                "validation_failed",
                str(skill_dir),
                f"Staged skill failed lint validation with {stage_report['summary']['errors']} error(s).",
                "Fix the reported lint findings in the request payload and retry.",
                details={"findings": stage_report["findings"]},
            )

        if dry_run:
            final_report = stage_report
        else:
            existed_skill_dir = skill_dir.exists()
            existed_agents_dir = openai_path.parent.exists()
            created_files: list[Path] = []
            try:
                _atomic_write_bytes(
                    skill_md_path,
                    skill_md_bytes,
                    exclusive=True,
                    on_published=created_files.append,
                )
                if openai_bytes is not None:
                    _atomic_write_bytes(
                        openai_path,
                        openai_bytes,
                        exclusive=True,
                        on_published=created_files.append,
                    )

                # Read-back verification using the exact same allowed_root as pre-commit/dry-run
                readback_skill = skill_md_path.read_bytes().decode("utf-8").replace("\r\n", "\n")
                readback_openai = (
                    openai_path.read_bytes().decode("utf-8").replace("\r\n", "\n")
                    if openai_path.exists()
                    else None
                )
                final_report = _validate_candidate_full(
                    skill_dir=skill_dir,
                    allowed_root=allowed_root,
                    host=host,
                    candidate_skill_text=readback_skill,
                    candidate_openai_text=readback_openai,
                )
                if not final_report["ok"]:
                    raise OpsError(
                        "validation_failed",
                        str(skill_dir),
                        f"Post-write lint failed with {final_report['summary']['errors']} error(s).",
                        "Fix the reported lint findings and retry.",
                        details={"findings": final_report["findings"]},
                    )
            except Exception as exc:
                rollback_errors: list[str] = []
                remaining_paths: list[str] = []
                for path in reversed(created_files):
                    try:
                        if path.exists():
                            path.unlink()
                    except OSError as rb_exc:
                        rollback_errors.append(f"{path}: {rb_exc}")
                        remaining_paths.append(lint_mod._rel_display(path, skill_dir))
                if not existed_agents_dir and openai_path.parent.exists():
                    try:
                        openai_path.parent.rmdir()
                    except OSError:
                        pass
                if not existed_skill_dir and skill_dir.exists():
                    try:
                        skill_dir.rmdir()
                    except OSError:
                        pass
                if isinstance(exc, OpsError):
                    if rollback_errors:
                        exc.details["rollback_errors"] = rollback_errors
                        exc.details["remaining_changed_paths"] = remaining_paths
                    raise exc
                raise OpsError(
                    "io_error",
                    str(skill_dir),
                    f"init failed: {exc}",
                    "Inspect directory state and retry.",
                    details={
                        **({"rollback_errors": rollback_errors, "remaining_changed_paths": remaining_paths} if rollback_errors else {}),
                    },
                ) from exc

    return {
        "ok": True,
        "operation": "init",
        "dry_run": dry_run,
        "host": host,
        "skill_dir": str(skill_dir),
        "changed_paths": changed_paths,
        "digests": {
            "SKILL.md": _sha256_bytes(skill_md_bytes),
            lint_mod.OPENAI_METADATA_RELPATH: _sha256_bytes(openai_bytes) if openai_bytes is not None else None,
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
    _validate_allowed_keys(payload, UPSERT_ALLOWED_KEYS, "upsert-metadata", skill_dir)

    skill_md_path = skill_dir / "SKILL.md"
    openai_path = skill_dir / lint_mod.OPENAI_METADATA_RELPATH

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
    openai_patch = payload.get("openai")
    if openai_patch is not None:
        _validate_openai_patch_types(openai_patch, openai_path)

    expected_digests = payload.get("expected_digests")
    digest_action = "Run 'skill_ops.py inspect <skill-dir>' and pass its complete 'digests' object as 'expected_digests'."
    if not isinstance(expected_digests, dict) or expected_digests.keys() != set(DIGEST_PATHS):
        raise OpsError(
            "invalid_payload",
            str(skill_dir),
            f"'expected_digests' must contain exactly these keys: {', '.join(DIGEST_PATHS)}.",
            digest_action,
        )
    for rel_key, value in expected_digests.items():
        if rel_key == lint_mod.OPENAI_METADATA_RELPATH and value is None:
            continue
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise OpsError(
                "invalid_payload",
                str(skill_dir),
                f"Expected a lowercase SHA-256 hex digest for {rel_key!r}. Only an absent adapter uses null.",
                digest_action,
            )

    with _skill_lock(skill_dir):
        _check_regular_contained(skill_md_path, allowed_root, allow_missing=False)
        _check_regular_contained(openai_path, allowed_root, allow_missing=True)

        orig_skill_bytes = skill_md_path.read_bytes()
        orig_skill_digest = _sha256_bytes(orig_skill_bytes)
        orig_skill_mode = stat.S_IMODE(os.stat(skill_md_path).st_mode)

        orig_openai_bytes = openai_path.read_bytes() if openai_path.exists() else None
        orig_openai_digest = _sha256_bytes(orig_openai_bytes) if orig_openai_bytes is not None else None
        orig_openai_mode = (
            stat.S_IMODE(os.stat(openai_path).st_mode) if openai_path.exists() else None
        )

        # Optimistic concurrency check under lock against exact raw-byte digests
        current_map = {
            "SKILL.md": orig_skill_digest,
            lint_mod.OPENAI_METADATA_RELPATH: orig_openai_digest,
        }
        for rel_key, actual_val in current_map.items():
            expected_val = expected_digests[rel_key]
            if actual_val != expected_val:
                raise OpsError(
                    "conflict_digest_mismatch",
                    str(skill_dir / rel_key),
                    f"Digest mismatch for '{rel_key}': expected {expected_val!r}, found {actual_val!r}.",
                    "Re-read the Canonical Source with 'inspect', reconcile changes, and retry with fresh expected_digests.",
                    details={"file": rel_key, "expected": expected_val, "actual": actual_val},
                )

        fm_text, orig_body_bytes, fm_start, skill_nl = _split_frontmatter_bytes(orig_skill_bytes)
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
        if not isinstance(fm_data, dict):
            raise OpsError(
                "validation_failed",
                str(skill_md_path),
                f"Existing SKILL.md frontmatter must be a YAML mapping, got {type(fm_data).__name__}.",
                "Repair SKILL.md frontmatter to be a YAML mapping before running upsert-metadata.",
            )

        new_fm = dict(fm_data)
        for key in unset_fm:
            new_fm.pop(key, None)
        new_fm.update(fm_patch)

        orig_openai_data: dict[str, Any] | None = None
        openai_nl = "\n"
        if orig_openai_bytes is not None:
            openai_nl = "\r\n" if b"\r\n" in orig_openai_bytes else "\n"
            try:
                parsed_openai, _ = lint_mod.parse_yaml(
                    orig_openai_bytes.decode("utf-8").replace("\r\n", "\n"), start_line=1
                )
            except (lint_mod.YamlParseError, UnicodeDecodeError) as exc:
                raise OpsError(
                    "validation_failed",
                    str(openai_path),
                    f"Existing agents/openai.yaml failed YAML parsing: {exc}.",
                    "Fix YAML syntax in agents/openai.yaml before running upsert-metadata.",
                ) from exc
            if not isinstance(parsed_openai, dict):
                raise OpsError(
                    "validation_failed",
                    str(openai_path),
                    f"Existing agents/openai.yaml must be a YAML mapping, got {type(parsed_openai).__name__}.",
                    "Repair agents/openai.yaml to be a YAML mapping before running upsert-metadata.",
                )
            orig_openai_data = parsed_openai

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
            host=host,
            skill_dir=skill_dir,
        )

        fm_changed = new_fm != fm_data
        openai_changed = new_openai != orig_openai_data

        candidate_skill_bytes = (
            render_frontmatter(new_fm, newline=skill_nl).encode("utf-8") + orig_body_bytes
            if fm_changed
            else orig_skill_bytes
        )
        candidate_openai_bytes = (
            render_openai_yaml(new_openai, newline=openai_nl).encode("utf-8")
            if (openai_changed and new_openai is not None)
            else orig_openai_bytes
        )

        candidate_skill_text = candidate_skill_bytes.decode("utf-8").replace("\r\n", "\n")
        candidate_openai_text = (
            candidate_openai_bytes.decode("utf-8").replace("\r\n", "\n")
            if candidate_openai_bytes is not None
            else None
        )

        # Full destination-aware validation BEFORE touching disk (same check for dry-run & apply!)
        pre_report = _validate_candidate_full(
            skill_dir=skill_dir,
            allowed_root=allowed_root,
            host=host,
            candidate_skill_text=candidate_skill_text,
            candidate_openai_text=candidate_openai_text,
        )
        if not pre_report["ok"]:
            raise OpsError(
                "validation_failed",
                str(skill_dir),
                f"Candidate skill failed lint validation with {pre_report['summary']['errors']} error(s).",
                "Fix the reported lint findings before applying metadata updates.",
                details={"findings": pre_report["findings"]},
            )

        changed_paths: list[str] = []
        if candidate_skill_bytes != orig_skill_bytes:
            changed_paths.append("SKILL.md")
        if candidate_openai_bytes != orig_openai_bytes:
            changed_paths.append(lint_mod.OPENAI_METADATA_RELPATH)

        if dry_run or not changed_paths:
            final_report = pre_report
        else:
            wrote_skill = False
            wrote_openai = False
            existed_agents_dir = openai_path.parent.exists()
            try:
                if "SKILL.md" in changed_paths:
                    _atomic_write_bytes(skill_md_path, candidate_skill_bytes, mode=orig_skill_mode)
                    wrote_skill = True
                if lint_mod.OPENAI_METADATA_RELPATH in changed_paths and candidate_openai_bytes is not None:
                    _atomic_write_bytes(openai_path, candidate_openai_bytes, mode=orig_openai_mode)
                    wrote_openai = True

                # Read-back verification using the exact same allowed_root as pre-commit/dry-run
                readback_skill = skill_md_path.read_bytes().decode("utf-8").replace("\r\n", "\n")
                readback_openai = (
                    openai_path.read_bytes().decode("utf-8").replace("\r\n", "\n")
                    if openai_path.exists()
                    else None
                )
                final_report = _validate_candidate_full(
                    skill_dir=skill_dir,
                    allowed_root=allowed_root,
                    host=host,
                    candidate_skill_text=readback_skill,
                    candidate_openai_text=readback_openai,
                )
                if not final_report["ok"]:
                    raise OpsError(
                        "validation_failed",
                        str(skill_dir),
                        f"Post-write lint failed with {final_report['summary']['errors']} error(s).",
                        "Inspect findings and fix remaining skill issues.",
                        details={"findings": final_report["findings"]},
                    )
            except Exception as exc:
                rollback_errors: list[str] = []
                remaining_paths: list[str] = []
                if wrote_openai:
                    try:
                        if orig_openai_bytes is not None:
                            _atomic_write_bytes(openai_path, orig_openai_bytes, mode=orig_openai_mode)
                        elif openai_path.exists():
                            openai_path.unlink()
                            if not existed_agents_dir and openai_path.parent.exists():
                                try:
                                    openai_path.parent.rmdir()
                                except OSError:
                                    pass
                    except Exception as rb_exc:
                        rollback_errors.append(f"{openai_path}: {rb_exc}")
                        remaining_paths.append(lint_mod.OPENAI_METADATA_RELPATH)
                if wrote_skill:
                    try:
                        _atomic_write_bytes(skill_md_path, orig_skill_bytes, mode=orig_skill_mode)
                    except Exception as rb_exc:
                        rollback_errors.append(f"{skill_md_path}: {rb_exc}")
                        remaining_paths.append("SKILL.md")
                if isinstance(exc, OpsError):
                    if rollback_errors:
                        exc.details["rollback_errors"] = rollback_errors
                        exc.details["remaining_changed_paths"] = remaining_paths
                    raise exc
                raise OpsError(
                    "io_error",
                    str(skill_dir),
                    f"upsert-metadata failed: {exc}",
                    "Inspect directory state and retry.",
                    details={
                        **({"rollback_errors": rollback_errors, "remaining_changed_paths": remaining_paths} if rollback_errors else {}),
                    },
                ) from exc

    return {
        "ok": True,
        "operation": "upsert-metadata",
        "dry_run": dry_run,
        "host": host,
        "skill_dir": str(skill_dir),
        "changed_paths": changed_paths,
        "digests": {
            "SKILL.md": _sha256_bytes(candidate_skill_bytes),
            lint_mod.OPENAI_METADATA_RELPATH: (
                _sha256_bytes(candidate_openai_bytes) if candidate_openai_bytes is not None else None
            ),
        },
        "lint": _lint_summary(final_report),
    }


def _build_parser() -> _JsonArgumentParser:
    parser = _JsonArgumentParser(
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
        ("inspect", "Read skill frontmatter, agents/openai.yaml, raw-byte SHA-256 digests, and lint status.", False, False),
        ("init", "Scaffold a new skill directory with validated SKILL.md and optional agents/openai.yaml.", True, True),
        ("upsert-metadata", "Update metadata while preserving body bytes. Pass inspect's complete 'digests' "
         "as 'expected_digests', including null for absent agents/openai.yaml, even with --dry-run.", True, True),
    ):
        sp = sub.add_parser(name, help=help_text, description=help_text)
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
    except OpsError as err:
        print(json.dumps(err.to_dict(), indent=2), file=sys.stderr)
        return err.exit_code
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
