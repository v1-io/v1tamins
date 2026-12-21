#!/usr/bin/env python3
"""Head-pinned GitHub PR review mutations and final readiness audit."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys


def _load_ledger_module():
    ledger_path = Path(__file__).resolve().with_name("fetch-review-ledger.py")
    try:
        if ledger_path.is_symlink() or not ledger_path.is_file():
            raise ImportError("Missing or linked dependency")
        spec = importlib.util.spec_from_file_location("fetch_review_ledger", ledger_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load sibling ledger module: {ledger_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not callable(module.GitHub) or not callable(module.collect_batch):
            raise ImportError("Incomplete review ledger")
        return module
    except (Exception, SystemExit):
        print(json.dumps({
            "ok": False, "code": "invalid_dependency",
            "error": "Missing, linked, or invalid sibling fetch-review-ledger.py. Use an intact package.",
        }), file=sys.stderr)
        raise SystemExit(1) from None


ledger = _load_ledger_module()

DISPOSITIONS = (
    "valid",
    "partial",
    "invalid",
    "duplicate",
    "already_fixed",
    "blocked",
)
ALLOWED_OPEN_THREAD_DISPOSITIONS = (
    "partial",
    "blocked",
    "waiting_on_reviewer",
)
REACTIONS = ("+1", "-1")
NON_FAILING_CONCLUSIONS = frozenset({"success", "neutral", "skipped"})
FAILING_CONCLUSIONS = (
    "failure",
    "cancelled",
    "timed_out",
    "action_required",
    "startup_failure",
    "stale",
)
ERROR_CODES = (
    "invalid_dependency",
    "head_sha_mismatch",
    "head_unreadable",
    "invalid_head_sha",
    "invalid_argument",
    "invalid_dispositions",
    "collection_failed",
    "write_failed",
    "write_unverified",
    "mark_ready_failed",
    "readback_unverified",
)

RESOLVE_THREAD_MUTATION = """
mutation($threadId: ID!) {
  resolveReviewThread(input: {threadId: $threadId}) {
    thread { id isResolved }
  }
}
""".strip()


class OpsError(Exception):
    """Structured fail-closed error for PR review operations."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_dict(self):
        return {"ok": False, "code": self.code, "error": self.message, **self.details}


def gh_cmd(*args):
    """Execute a gh CLI command that does not emit JSON and return stdout."""
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "GH_DEBUG": ""}
    try:
        result = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            stdin=subprocess.DEVNULL,
            env=env,
            timeout=60,
        )
    except FileNotFoundError as error:
        raise OpsError(
            "write_failed",
            "GitHub CLI (gh) is required. Install it and authenticate to GitHub.",
        ) from error
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as error:
        raise OpsError(
            "write_failed",
            f"gh {args[0]} could not complete: {error.__class__.__name__}",
        ) from error
    if result.returncode:
        detail = result.stderr.strip()[:500] or f"exit {result.returncode}"
        raise OpsError("write_failed", f"gh {args[0]} failed ({detail})")
    return result.stdout


def schema_document():
    """Return the machine-readable CLI and audit contract."""
    return {
        "tool": "pr-review-ops",
        "version": "1",
        "dispositions": list(DISPOSITIONS),
        "allowed_open_thread_dispositions": list(ALLOWED_OPEN_THREAD_DISPOSITIONS),
        "reactions": list(REACTIONS),
        "non_failing_check_conclusions": sorted(NON_FAILING_CONCLUSIONS),
        "failing_check_conclusions": list(FAILING_CONCLUSIONS),
        "error_codes": list(ERROR_CODES),
        "subcommands": {
            "describe-schema": {
                "aliases": ["schema", "--describe-schema"],
                "description": "Print this JSON contract for all subcommands, dispositions, reactions, error codes, and audit checks.",
                "required_args": [],
                "optional_args": [],
            },
            "reply": {
                "description": "Post a head-pinned inline review reply or PR-level comment and verify html_url.",
                "required_args": ["pr", "--expected-head"],
                "mutually_exclusive_required": [
                    ["--comment-id", "--pr-comment"],
                    ["--body", "--body-file"],
                ],
                "output_fields": ["ok", "action", "pr", "head", "target", "url", "id", "in_reply_to"],
            },
            "resolve-thread": {
                "description": "Resolve a GitHub review thread on the PR's host after verifying headRefOid and confirm isResolved: true.",
                "required_args": ["pr", "--expected-head", "--thread-id"],
                "output_fields": ["ok", "action", "pr", "head", "thread_id", "is_resolved"],
            },
            "react": {
                "description": "Add a +1 or -1 reaction after verifying actor dedup and rechecking headRefOid.",
                "required_args": ["pr", "--expected-head", "--reaction"],
                "mutually_exclusive_required": [
                    ["--review-comment-id", "--issue-comment-id"],
                ],
                "output_fields": [
                    "ok",
                    "action",
                    "status",
                    "pr",
                    "head",
                    "actor",
                    "reaction",
                    "comment_kind",
                    "comment_id",
                    "id",
                ],
            },
            "audit-ready": {
                "description": "Rebuild the head-pinned review ledger, verify latest check runs, unresolved threads (including outdated ones), and optional dispositions, and optionally mark a draft PR ready with post-action readback.",
                "required_args": ["pr"],
                "optional_args": ["--expected-head", "--dispositions", "--mark-ready"],
                "dispositions_file_schema": {
                    "items": [
                        {
                            "id": "ledger item id (int or str)",
                            "kind": "item kind (required whenever multiple ledger items share an id, e.g. aggregate_finding vs issue_comment or annotation vs check_run)",
                            "ordinal": "optional 1-based index among items sharing (kind, id) for disambiguating multiple aggregate_finding or annotation items",
                            "path": "optional file path for disambiguating aggregate_finding or annotation items",
                            "line": "optional line number for disambiguating aggregate_finding or annotation items",
                            "end_line": "optional end line number for disambiguating annotation items",
                            "title": "optional title for disambiguating aggregate_finding or annotation items",
                            "disposition": "one of dispositions",
                            "reply": "non-empty reply URL or reference",
                            "remediation": "required for valid/partial unless block_reason/reason is supplied",
                            "reason": "required for blocked items and intentionally open threads",
                            "thread_id": "optional GraphQL thread ID",
                        }
                    ],
                    "threads": {
                        "<thread_id>": {
                            "disposition": "one of allowed_open_thread_dispositions",
                            "reason": "non-empty reason the thread remains open",
                        }
                    },
                },
                "output_fields": [
                    "ok",
                    "ready",
                    "pr",
                    "head",
                    "is_draft",
                    "marked_ready",
                    "readback_verified",
                    "checks_summary",
                    "open_threads",
                    "audit_blockers",
                ],
            },
        },
        "audit_ready_checks": [
            "live PR headRefOid matches --expected-head when provided and stays stable across ledger collection",
            "latest check_run per check name has status=completed and a non-failing conclusion (success, neutral, skipped); superseded earlier runs on the same head are collapsed and skipped runs are surfaced in checks_summary (callers verify required-check policy and legacy commit statuses via 'gh pr checks <pr-url> --required')",
            "no unresolved review threads remain (including isOutdated=true threads where isResolved is still false) unless --dispositions explicitly lists the thread with disposition in partial/blocked/waiting_on_reviewer and a non-empty reason",
            "when --dispositions is provided, every active feedback item matches a distinct disposition entry one-to-one (shared IDs across issue_comment/aggregate_finding or check_run/annotation must be disambiguated by kind and title/path/line/ordinal) with a valid disposition, non-empty reply, and remediation or explicit block reason for valid/partial items",
            "when --mark-ready is passed on a ready PR, gh pr ready runs for drafts and post-action readback verifies headRefOid matches the audited head and isDraft is false",
        ],
    }


def resolve_pr_target(github, pr_value):
    """Resolve a PR number or HTTPS PR URL into a Target."""
    try:
        parsed = ledger.parse_target(pr_value)
    except ledger.LedgerError as error:
        raise OpsError("invalid_argument", str(error)) from error
    if isinstance(parsed, ledger.Target):
        return parsed
    try:
        repo = github.current_repo()
    except ledger.LedgerError as error:
        raise OpsError("head_unreadable", str(error)) from error
    return ledger.Target(repo, parsed)


def validate_head_sha(value):
    if not isinstance(value, str) or not ledger.SHA.fullmatch(value):
        raise OpsError(
            "invalid_head_sha",
            f"Expected a 40-character lowercase hex commit SHA, got {value!r}",
        )
    return value


def validate_positive_int(value, flag_name):
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise OpsError("invalid_argument", f"{flag_name} must be a positive integer")
    return value


def fetch_live_pr_state(github, target, fields="headRefOid,isDraft,url,number"):
    """Fetch and strictly validate live PR state from GitHub."""
    try:
        data = github.run("pr", "view", target.url, "--json", fields)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        url = ledger.field(data, "url", str)
        actual = ledger.parse_target(url)
        number = ledger.field(data, "number", int)
        head = ledger.field(data, "headRefOid", str)
        is_draft = ledger.field(data, "isDraft", bool)
        if actual.key != target.key or number != target.number:
            raise ValueError("PR identity differs from the requested target")
        if not ledger.SHA.fullmatch(head):
            raise ValueError("headRefOid is missing or invalid")
        return {
            "url": url,
            "number": number,
            "headRefOid": head,
            "isDraft": is_draft,
        }
    except (KeyError, ValueError, TypeError, AttributeError, ledger.LedgerError) as error:
        raise OpsError(
            "head_unreadable",
            f"{target.url}: could not read live PR head ({error})",
            pr=target.url,
        ) from error


def require_matching_head(github, target, expected_head):
    """Fail closed unless live headRefOid exactly matches expected_head."""
    expected = validate_head_sha(expected_head)
    state = fetch_live_pr_state(github, target, fields="headRefOid,isDraft,url,number")
    if state["headRefOid"] != expected:
        raise OpsError(
            "head_sha_mismatch",
            f"{target.url}: expected head {expected}, but live head is {state['headRefOid']}",
            pr=target.url,
            expected_head=expected,
            actual_head=state["headRefOid"],
        )
    return state


def read_body(body_text, body_file):
    if body_file is not None:
        try:
            text = Path(body_file).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise OpsError(
                "invalid_argument",
                f"Could not read --body-file {body_file!r}: {error}",
            ) from error
    else:
        text = body_text
    if not isinstance(text, str) or not text.strip():
        raise OpsError("invalid_argument", "Reply body must be non-empty.")
    return text


def run_reply(github, pr_value, expected_head, *, comment_id=None, pr_comment=False, body=None, body_file=None):
    target = resolve_pr_target(github, pr_value)
    text = read_body(body, body_file)
    if comment_id is not None:
        validate_positive_int(comment_id, "--comment-id")
    elif not pr_comment:
        raise OpsError("invalid_argument", "Specify either --comment-id or --pr-comment.")

    require_matching_head(github, target, expected_head)

    if comment_id is not None:
        endpoint = f"repos/{target.repo.name}/pulls/{target.number}/comments/{comment_id}/replies"
        reply_target = "inline"
    else:
        endpoint = f"repos/{target.repo.name}/issues/{target.number}/comments"
        reply_target = "pr_comment"

    try:
        response = github.run(
            "api",
            "--hostname",
            target.repo.host,
            "--method",
            "POST",
            endpoint,
            "--raw-field",
            f"body={text}",
        )
    except ledger.LedgerError as error:
        raise OpsError("write_failed", f"{target.url}: reply failed ({error})", pr=target.url) from error

    try:
        if not isinstance(response, dict):
            raise ValueError("expected JSON object response")
        html_url = ledger.field(response, "html_url", str)
        if not html_url.startswith("https://"):
            raise ValueError("html_url is missing or not HTTPS")
        created_id = ledger.field(response, "id", int)
    except (KeyError, ValueError, TypeError) as error:
        raise OpsError(
            "write_unverified",
            f"{target.url}: reply response could not be verified ({error})",
            pr=target.url,
            head=expected_head,
        ) from error

    result = {
        "ok": True,
        "action": "reply",
        "pr": target.url,
        "head": expected_head,
        "target": reply_target,
        "url": html_url,
        "id": created_id,
    }
    if comment_id is not None:
        result["in_reply_to"] = comment_id
    return result


def run_resolve_thread(github, pr_value, expected_head, thread_id):
    target = resolve_pr_target(github, pr_value)
    if not isinstance(thread_id, str) or not thread_id.strip():
        raise OpsError("invalid_argument", "--thread-id must be a non-empty GraphQL ID.")
    thread_id = thread_id.strip()

    require_matching_head(github, target, expected_head)

    try:
        response = github.run(
            "api",
            "graphql",
            "--hostname",
            target.repo.host,
            "--raw-field",
            f"query={RESOLVE_THREAD_MUTATION}",
            "--raw-field",
            f"threadId={thread_id}",
        )
    except ledger.LedgerError as error:
        raise OpsError(
            "write_failed",
            f"{target.url}: resolveReviewThread failed ({error})",
            pr=target.url,
            thread_id=thread_id,
        ) from error

    try:
        if not isinstance(response, dict) or response.get("errors"):
            raise ValueError("GraphQL returned errors")
        thread = response["data"]["resolveReviewThread"]["thread"]
        if not isinstance(thread, dict):
            raise ValueError("missing thread object in response")
        returned_id = ledger.field(thread, "id", str)
        is_resolved = ledger.field(thread, "isResolved", bool)
        if returned_id != thread_id or is_resolved is not True:
            raise ValueError(
                f"expected thread {thread_id!r} with isResolved=true, got id={returned_id!r} isResolved={is_resolved!r}"
            )
    except (KeyError, ValueError, TypeError) as error:
        raise OpsError(
            "write_unverified",
            f"{target.url}: thread resolution could not be verified ({error})",
            pr=target.url,
            head=expected_head,
            thread_id=thread_id,
        ) from error

    return {
        "ok": True,
        "action": "resolve_thread",
        "pr": target.url,
        "head": expected_head,
        "thread_id": thread_id,
        "is_resolved": True,
    }


def fetch_current_actor(github, host):
    try:
        user = github.run("api", "--hostname", host, "user")
        if not isinstance(user, dict):
            raise ValueError("expected user JSON object")
        login = ledger.field(user, "login", str).strip()
        if not login:
            raise ValueError("empty login")
        return login
    except (KeyError, ValueError, TypeError, ledger.LedgerError) as error:
        raise OpsError("write_failed", f"Could not determine current GitHub actor on {host}: {error}") from error


def run_react(github, pr_value, expected_head, *, review_comment_id=None, issue_comment_id=None, reaction):
    target = resolve_pr_target(github, pr_value)
    if reaction not in REACTIONS:
        raise OpsError(
            "invalid_argument",
            f"Unsupported reaction {reaction!r}. Allowed values: {', '.join(REACTIONS)}.",
        )
    if review_comment_id is not None:
        validate_positive_int(review_comment_id, "--review-comment-id")
        comment_kind = "review_comment"
        comment_id = review_comment_id
        endpoint = f"repos/{target.repo.name}/pulls/comments/{comment_id}/reactions"
    elif issue_comment_id is not None:
        validate_positive_int(issue_comment_id, "--issue-comment-id")
        comment_kind = "issue_comment"
        comment_id = issue_comment_id
        endpoint = f"repos/{target.repo.name}/issues/comments/{comment_id}/reactions"
    else:
        raise OpsError("invalid_argument", "Specify either --review-comment-id or --issue-comment-id.")

    require_matching_head(github, target, expected_head)
    actor = fetch_current_actor(github, target.repo.host)

    try:
        pages = ledger.array(
            github.run(
                "api",
                "--hostname",
                target.repo.host,
                "--method",
                "GET",
                f"{endpoint}?per_page=100",
                "--paginate",
                "--slurp",
                "-H",
                "Accept: application/vnd.github+json",
            )
        )
        existing = [item for page in pages for item in ledger.array(page)]
    except (ValueError, TypeError, ledger.LedgerError) as error:
        raise OpsError(
            "write_failed",
            f"{target.url}: could not list existing reactions ({error})",
            pr=target.url,
        ) from error

    for item in existing:
        if not isinstance(item, dict):
            continue
        user = item.get("user")
        login = user.get("login") if isinstance(user, dict) else None
        if (
            isinstance(login, str)
            and login.casefold() == actor.casefold()
            and item.get("content") == reaction
        ):
            return {
                "ok": True,
                "action": "react",
                "status": "skipped_already_present",
                "pr": target.url,
                "head": expected_head,
                "actor": actor,
                "reaction": reaction,
                "comment_kind": comment_kind,
                "comment_id": comment_id,
            }

    # Recheck head immediately before writing the reaction.
    require_matching_head(github, target, expected_head)

    try:
        created = github.run(
            "api",
            "--hostname",
            target.repo.host,
            "--method",
            "POST",
            endpoint,
            "-H",
            "Accept: application/vnd.github+json",
            "--raw-field",
            f"content={reaction}",
        )
    except ledger.LedgerError as error:
        raise OpsError("write_failed", f"{target.url}: failed to add reaction ({error})", pr=target.url) from error

    try:
        if not isinstance(created, dict):
            raise ValueError("expected JSON object response")
        returned_content = ledger.field(created, "content", str)
        returned_user = created.get("user")
        if not isinstance(returned_user, dict):
            raise ValueError("missing user object in reaction response")
        returned_actor = ledger.field(returned_user, "login", str)
        if returned_content != reaction or returned_actor.casefold() != actor.casefold():
            raise ValueError(
                f"expected actor={actor!r} content={reaction!r}, got actor={returned_actor!r} content={returned_content!r}"
            )
    except (KeyError, ValueError, TypeError) as error:
        raise OpsError(
            "write_unverified",
            f"{target.url}: reaction response could not be verified ({error})",
            pr=target.url,
            head=expected_head,
            actor=actor,
            reaction=reaction,
        ) from error

    return {
        "ok": True,
        "action": "react",
        "status": "created",
        "pr": target.url,
        "head": expected_head,
        "actor": actor,
        "reaction": reaction,
        "comment_kind": comment_kind,
        "comment_id": comment_id,
        "id": created.get("id"),
    }


def _non_empty_str(value):
    return isinstance(value, str) and bool(value.strip())


def load_dispositions(path_str):
    """Parse and normalize a dispositions JSON file."""
    try:
        raw = json.loads(Path(path_str).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise OpsError("invalid_dispositions", f"Could not load dispositions file {path_str!r}: {error}") from error

    if not isinstance(raw, dict):
        raise OpsError("invalid_dispositions", "Dispositions file must contain a JSON object.")

    entries = []
    threads_by_id = {}

    raw_items = raw.get("items", [])
    if isinstance(raw_items, dict):
        item_records = []
        for key, val in raw_items.items():
            if not isinstance(val, dict):
                raise OpsError("invalid_dispositions", f"Item disposition for {key!r} must be an object.")
            item_records.append({"id": key, **val})
    elif isinstance(raw_items, list):
        item_records = raw_items
    else:
        raise OpsError("invalid_dispositions", "'items' in dispositions file must be a list or object.")

    for entry in item_records:
        if not isinstance(entry, dict) or "id" not in entry:
            raise OpsError("invalid_dispositions", "Every disposition item entry must be an object with an 'id'.")
        if "ordinal" in entry and (
            not isinstance(entry["ordinal"], int) or isinstance(entry["ordinal"], bool) or entry["ordinal"] <= 0
        ):
            raise OpsError("invalid_dispositions", "Disposition 'ordinal' must be a positive integer.")
        for line_field in ("line", "end_line"):
            if line_field in entry and (
                not isinstance(entry[line_field], int) or isinstance(entry[line_field], bool)
            ):
                raise OpsError("invalid_dispositions", f"Disposition {line_field!r} must be an integer.")
        entries.append(entry)
        if _non_empty_str(entry.get("thread_id")):
            threads_by_id[entry["thread_id"].strip()] = entry

    raw_threads = raw.get("threads", {})
    if isinstance(raw_threads, dict):
        for thread_id, entry in raw_threads.items():
            if not isinstance(entry, dict):
                raise OpsError("invalid_dispositions", f"Thread disposition for {thread_id!r} must be an object.")
            threads_by_id[str(thread_id)] = entry
    elif isinstance(raw_threads, list):
        for entry in raw_threads:
            if not isinstance(entry, dict) or not _non_empty_str(entry.get("thread_id")):
                raise OpsError("invalid_dispositions", "Every entry in 'threads' list must have a non-empty 'thread_id'.")
            threads_by_id[entry["thread_id"].strip()] = entry
    else:
        raise OpsError("invalid_dispositions", "'threads' in dispositions file must be an object or list.")

    return {
        "entries": entries,
        "threads_by_id": threads_by_id,
    }


def _entry_disambiguator_score(entry, item, ordinal, *, id_count, kind_id_count):
    """Return a specificity score tuple if entry matches item, or None."""
    if str(entry["id"]) != str(item["id"]):
        return None

    entry_kind = entry.get("kind")
    if _non_empty_str(entry_kind):
        if entry_kind.strip() != item["kind"]:
            return None
        has_kind = 1
    else:
        # Untyped entries may match only when the item ID is unique in the active ledger.
        if id_count > 1:
            return None
        has_kind = 0

    disambiguators = 0
    if "ordinal" in entry:
        if entry["ordinal"] != ordinal:
            return None
        disambiguators += 1

    if _non_empty_str(entry.get("title")):
        if (item.get("title") or "").strip() != entry["title"].strip():
            return None
        disambiguators += 1

    if _non_empty_str(entry.get("path")):
        if item.get("path") != entry["path"].strip():
            return None
        disambiguators += 1

    if "line" in entry:
        if item.get("line") != entry["line"]:
            return None
        disambiguators += 1

    if "end_line" in entry:
        if item.get("end_line") != entry["end_line"]:
            return None
        disambiguators += 1

    if kind_id_count > 1 and disambiguators == 0:
        return None

    return (disambiguators, has_kind)


def _match_item_disposition(entries, used_indices, item, ordinal, *, id_count, kind_id_count):
    """Match an active ledger item one-to-one with the most specific unused disposition entry."""
    best_idx = None
    best_score = None
    for idx, entry in enumerate(entries):
        if idx in used_indices:
            continue
        score = _entry_disambiguator_score(
            entry,
            item,
            ordinal,
            id_count=id_count,
            kind_id_count=kind_id_count,
        )
        if score is not None and (best_score is None or score > best_score):
            best_score = score
            best_idx = idx
    if best_idx is None:
        return None
    used_indices.add(best_idx)
    return entries[best_idx]


def _check_run_effective_id(run):
    ids = [run["id"]]
    for extra in run.get("also_seen_in") or ():
        if isinstance(extra, dict) and isinstance(extra.get("id"), int):
            ids.append(extra["id"])
    return max(ids)


def _check_run_all_ids(run):
    ids = {run["id"]}
    for extra in run.get("also_seen_in") or ():
        if isinstance(extra, dict) and isinstance(extra.get("id"), int):
            ids.add(extra["id"])
    return ids


def _is_silent_passing_check(item):
    if item["kind"] != "check_run":
        return False
    status = item.get("status")
    conclusion = (item.get("conclusion") or "").lower()
    has_output = bool((item.get("title") or "").strip() or (item.get("body") or "").strip())
    return status == "completed" and conclusion in NON_FAILING_CONCLUSIONS and not has_output


def run_audit_ready(
    github,
    pr_value,
    *,
    expected_head=None,
    dispositions_path=None,
    mark_ready=False,
    run_cmd=gh_cmd,
):
    target = resolve_pr_target(github, pr_value)
    dispositions = load_dispositions(dispositions_path) if dispositions_path is not None else None

    if expected_head is not None:
        state = require_matching_head(github, target, expected_head)
    else:
        state = fetch_live_pr_state(github, target, fields="headRefOid,isDraft,url,number")

    audited_head = state["headRefOid"]
    is_draft = state["isDraft"]

    try:
        # Include resolved/outdated threads so unresolved outdated threads cannot vanish silently.
        batch = ledger.collect_batch(github, [target.url], all_open=False, include_resolved=True)
        pull_requests = batch.get("pull_requests", [])
        if len(pull_requests) != 1:
            raise ledger.LedgerError("expected exactly one pull request in collected ledger")
        pr_ledger = pull_requests[0]
    except (ledger.LedgerError, KeyError, TypeError, ValueError) as error:
        raise OpsError(
            "collection_failed",
            f"{target.url}: review ledger collection failed ({error})",
            pr=target.url,
            head=audited_head,
        ) from error

    ledger_head = pr_ledger["pr"]["headRefOid"]
    if ledger_head != audited_head:
        raise OpsError(
            "head_sha_mismatch",
            f"{target.url}: head moved during audit (live={audited_head}, ledger={ledger_head})",
            pr=target.url,
            expected_head=audited_head,
            actual_head=ledger_head,
        )

    items = pr_ledger["items"]
    audit_blockers = []

    # 1. Check runs: collapse by latest run ID per check name so reruns supersede older failures.
    check_runs = [item for item in items if item["kind"] == "check_run"]
    runs_by_name = {}
    for run in check_runs:
        runs_by_name.setdefault(run["name"], []).append(run)

    latest_check_runs = []
    superseded_checks = []
    superseded_run_ids = set()
    for name, group in runs_by_name.items():
        group_sorted = sorted(group, key=_check_run_effective_id)
        latest = group_sorted[-1]
        latest_id = _check_run_effective_id(latest)
        latest_check_runs.append(latest)
        for older in group_sorted[:-1]:
            superseded_run_ids.update(_check_run_all_ids(older))
            superseded_checks.append(
                {
                    "id": older["id"],
                    "name": older["name"],
                    "status": older["status"],
                    "conclusion": older["conclusion"],
                    "url": older["url"],
                    "superseded_by": latest_id,
                }
            )

    passed_checks = []
    skipped_checks = []
    pending_checks = []
    failing_checks = []

    for run in latest_check_runs:
        summary = {
            "id": run["id"],
            "name": run["name"],
            "status": run["status"],
            "conclusion": run["conclusion"],
            "url": run["url"],
        }
        conclusion = (run["conclusion"] or "").lower()
        if run["status"] != "completed":
            pending_checks.append(summary)
            audit_blockers.append(
                {
                    "kind": "pending_check",
                    **summary,
                    "message": f"Check {run['name']!r} is still {run['status']}.",
                }
            )
        elif conclusion not in NON_FAILING_CONCLUSIONS:
            failing_checks.append(summary)
            audit_blockers.append(
                {
                    "kind": "failing_check",
                    **summary,
                    "message": f"Check {run['name']!r} concluded with {run['conclusion'] or 'unknown'!r}.",
                }
            )
        else:
            passed_checks.append(summary)
            if conclusion == "skipped":
                skipped_checks.append(summary)

    checks_summary = {
        "total": len(latest_check_runs),
        "passed": len(passed_checks),
        "skipped": skipped_checks,
        "superseded": superseded_checks,
        "pending": pending_checks,
        "failing": failing_checks,
        "note": (
            "Covers latest GitHub Check Runs per name (non-failing conclusions: success, neutral, skipped). "
            "Verify required-check policy and legacy commit statuses via 'gh pr checks <pr-url> --required'."
        ),
    }

    # 2. Unresolved review threads: keep ALL threads where isResolved is False (including isOutdated=True).
    threads_map = {}
    for item in items:
        if item["kind"] != "review_comment":
            continue
        thread = item.get("thread") or {}
        if thread.get("isResolved") is True:
            continue
        tid = thread["id"]
        entry = threads_map.setdefault(
            tid,
            {
                "thread_id": tid,
                "comment_ids": [],
                "is_outdated": bool(thread.get("isOutdated")),
                "path": item.get("path"),
                "line": item.get("line"),
                "url": item.get("url"),
            },
        )
        entry["comment_ids"].append(item["id"])

    open_threads = []
    for tid, info in threads_map.items():
        allowed_entry = None
        if dispositions is not None:
            candidates = []
            if tid in dispositions["threads_by_id"]:
                candidates.append(dispositions["threads_by_id"][tid])
            comment_id_strs = {str(cid) for cid in info["comment_ids"]}
            for entry in dispositions["entries"]:
                entry_kind = entry.get("kind")
                if (
                    str(entry["id"]) in comment_id_strs
                    and (not _non_empty_str(entry_kind) or entry_kind.strip() == "review_comment")
                ):
                    candidates.append(entry)
            for candidate in candidates:
                if (
                    candidate.get("disposition") in ALLOWED_OPEN_THREAD_DISPOSITIONS
                    and _non_empty_str(candidate.get("reason") or candidate.get("block_reason"))
                ):
                    allowed_entry = candidate
                    break

        if allowed_entry is not None:
            reason = (allowed_entry.get("reason") or allowed_entry.get("block_reason")).strip()
            open_threads.append(
                {
                    **info,
                    "intentionally_open": True,
                    "disposition": allowed_entry["disposition"],
                    "reason": reason,
                }
            )
        else:
            open_threads.append({**info, "intentionally_open": False})
            audit_blockers.append(
                {
                    "kind": "open_thread",
                    "thread_id": tid,
                    "comment_ids": info["comment_ids"],
                    "is_outdated": info["is_outdated"],
                    "url": info["url"],
                    "message": (
                        f"Review thread {tid} is unresolved"
                        f"{' (outdated)' if info['is_outdated'] else ''} "
                        "and not justified as intentionally open."
                    ),
                }
            )

    # 3. Dispositions completeness and reply verification when provided.
    if dispositions is not None:
        all_entries = dispositions["entries"]
        recorded_reply_urls = {}
        for entry in all_entries:
            reply_val = entry.get("reply")
            if _non_empty_str(reply_val):
                recorded_reply_urls.setdefault(reply_val.strip(), set()).add(str(entry["id"]))

        # Filter to active feedback items that require dispositioning.
        latest_check_run_ptrs = {id(run) for run in latest_check_runs}
        active_items = []
        for item in items:
            if item["kind"] == "review_comment" and (item.get("thread") or {}).get("isResolved") is True:
                continue
            if item["kind"] == "check_run" and id(item) not in latest_check_run_ptrs:
                continue
            if item["kind"] == "annotation" and _check_run_all_ids(item).issubset(superseded_run_ids):
                continue
            if _is_silent_passing_check(item):
                continue
            active_items.append(item)

        id_counts = {}
        kind_id_counts = {}
        for item in active_items:
            sid = str(item["id"])
            id_counts[sid] = id_counts.get(sid, 0) + 1
            kkey = (item["kind"], sid)
            kind_id_counts[kkey] = kind_id_counts.get(kkey, 0) + 1

        seen_ordinals = {}
        used_entry_indices = set()
        for item in active_items:
            sid = str(item["id"])
            kkey = (item["kind"], sid)
            ordinal = seen_ordinals.get(kkey, 0) + 1
            seen_ordinals[kkey] = ordinal

            entry = _match_item_disposition(
                all_entries,
                used_entry_indices,
                item,
                ordinal,
                id_count=id_counts[sid],
                kind_id_count=kind_id_counts[kkey],
            )
            item_url = item.get("url")
            if (
                entry is None
                and isinstance(item_url, str)
                and item_url in recorded_reply_urls
                and bool(recorded_reply_urls[item_url] - {sid})
            ):
                # Skip comments that are themselves recorded as replies to other items.
                continue
            if entry is None:
                audit_blockers.append(
                    {
                        "kind": "missing_disposition",
                        "item_id": item["id"],
                        "item_kind": item["kind"],
                        "ordinal": ordinal,
                        "path": item.get("path"),
                        "line": item.get("line"),
                        "title": item.get("title"),
                        "url": item.get("url"),
                        "message": f"Active ledger item {item['id']} ({item['kind']} #{ordinal}) has no disposition.",
                    }
                )
                continue

            disposition = entry.get("disposition")
            if disposition not in DISPOSITIONS:
                audit_blockers.append(
                    {
                        "kind": "invalid_disposition",
                        "item_id": item["id"],
                        "item_kind": item["kind"],
                        "disposition": disposition,
                        "message": f"Item {item['id']} has invalid disposition {disposition!r}.",
                    }
                )
                continue

            if not _non_empty_str(entry.get("reply")):
                audit_blockers.append(
                    {
                        "kind": "missing_reply",
                        "item_id": item["id"],
                        "item_kind": item["kind"],
                        "disposition": disposition,
                        "message": f"Item {item['id']} ({disposition}) is missing a non-empty reply URL or reference.",
                    }
                )

            if disposition in ("valid", "partial"):
                has_remediation = _non_empty_str(entry.get("remediation"))
                has_block_reason = _non_empty_str(entry.get("block_reason")) or (
                    disposition == "partial" and _non_empty_str(entry.get("reason"))
                )
                explicitly_unaddressed = entry.get("addressed") is False
                if (explicitly_unaddressed and not has_block_reason) or (not has_remediation and not has_block_reason):
                    audit_blockers.append(
                        {
                            "kind": "unaddressed_item",
                            "item_id": item["id"],
                            "item_kind": item["kind"],
                            "disposition": disposition,
                            "message": f"Item {item['id']} ({disposition}) has neither remediation nor an explicit block reason.",
                        }
                    )
            elif disposition == "blocked":
                if not _non_empty_str(entry.get("reason") or entry.get("block_reason")):
                    audit_blockers.append(
                        {
                            "kind": "missing_block_reason",
                            "item_id": item["id"],
                            "item_kind": item["kind"],
                            "disposition": disposition,
                            "message": f"Blocked item {item['id']} requires a non-empty reason.",
                        }
                    )

    ready = len(audit_blockers) == 0
    marked_ready = False
    readback_verified = False

    if mark_ready and ready:
        if is_draft:
            try:
                run_cmd("pr", "ready", target.url)
            except OpsError as error:
                raise OpsError(
                    "mark_ready_failed",
                    f"{target.url}: gh pr ready failed ({error.message})",
                    pr=target.url,
                    head=audited_head,
                ) from error
            marked_ready = True

        try:
            readback = fetch_live_pr_state(github, target, fields="number,url,headRefOid,isDraft")
        except OpsError as error:
            raise OpsError(
                "readback_unverified",
                f"{target.url}: post-ready readback failed ({error.message})",
                pr=target.url,
                head=audited_head,
                marked_ready=marked_ready,
                readback_verified=False,
            ) from error

        if readback["headRefOid"] != audited_head or readback["isDraft"] is not False:
            raise OpsError(
                "readback_unverified",
                (
                    f"{target.url}: post-ready readback failed verification "
                    f"(expected head={audited_head} isDraft=false, "
                    f"got head={readback['headRefOid']} isDraft={readback['isDraft']})"
                ),
                pr=target.url,
                expected_head=audited_head,
                actual_head=readback["headRefOid"],
                is_draft=readback["isDraft"],
                marked_ready=marked_ready,
                readback_verified=False,
            )

        is_draft = False
        readback_verified = True

    return {
        "ok": True,
        "ready": ready,
        "pr": target.url,
        "head": audited_head,
        "is_draft": is_draft,
        "marked_ready": marked_ready,
        "readback_verified": readback_verified,
        "checks_summary": checks_summary,
        "open_threads": open_threads,
        "audit_blockers": audit_blockers,
    }


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--describe-schema",
        action="store_true",
        help="Print the JSON contract for all subcommands and exit.",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("describe-schema", aliases=["schema"], help="Print JSON schema for all subcommands.")

    p_reply = sub.add_parser("reply", help="Post a head-pinned inline reply or PR-level comment.")
    p_reply.add_argument("pr", metavar="PR", help="PR number or HTTPS GitHub PR URL")
    p_reply.add_argument("--expected-head", required=True, help="Expected 40-hex PR headRefOid")
    target_group = p_reply.add_mutually_exclusive_group(required=True)
    target_group.add_argument("--comment-id", type=int, help="Review comment ID to reply to inline")
    target_group.add_argument("--pr-comment", action="store_true", help="Post a PR-level issue comment")
    body_group = p_reply.add_mutually_exclusive_group(required=True)
    body_group.add_argument("--body", help="Comment body text")
    body_group.add_argument("--body-file", help="Path to UTF-8 file containing comment body")

    p_resolve = sub.add_parser("resolve-thread", help="Resolve a review thread after verifying PR head.")
    p_resolve.add_argument("pr", metavar="PR", help="PR number or HTTPS GitHub PR URL")
    p_resolve.add_argument("--expected-head", required=True, help="Expected 40-hex PR headRefOid")
    p_resolve.add_argument("--thread-id", required=True, help="GraphQL PullRequestReviewThread node ID")

    p_react = sub.add_parser("react", help="Add a +1 or -1 reaction with actor dedup and head check.")
    p_react.add_argument("pr", metavar="PR", help="PR number or HTTPS GitHub PR URL")
    p_react.add_argument("--expected-head", required=True, help="Expected 40-hex PR headRefOid")
    comment_group = p_react.add_mutually_exclusive_group(required=True)
    comment_group.add_argument("--review-comment-id", type=int, help="Line-specific review comment ID")
    comment_group.add_argument("--issue-comment-id", type=int, help="PR-level issue comment ID")
    p_react.add_argument("--reaction", required=True, help="Reaction content (+1 or -1)")

    p_audit = sub.add_parser("audit-ready", help="Audit checks, threads, and dispositions, and optionally mark ready.")
    p_audit.add_argument("pr", metavar="PR", help="PR number or HTTPS GitHub PR URL")
    p_audit.add_argument("--expected-head", help="Expected 40-hex PR headRefOid")
    p_audit.add_argument("--dispositions", help="Path to JSON dispositions file")
    p_audit.add_argument("--mark-ready", action="store_true", help="Mark draft PR ready and verify readback if audit passes")

    return parser


def main(argv=None, *, github=None, run_cmd=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.describe_schema or args.command in ("describe-schema", "schema"):
        print(json.dumps(schema_document(), ensure_ascii=False, indent=2))
        return 0

    if not args.command:
        parser.error("a subcommand is required (describe-schema, reply, resolve-thread, react, audit-ready)")

    gh = github or ledger.GitHub()
    cmd_runner = run_cmd or gh_cmd

    try:
        if args.command == "reply":
            result = run_reply(
                gh,
                args.pr,
                args.expected_head,
                comment_id=args.comment_id,
                pr_comment=args.pr_comment,
                body=args.body,
                body_file=args.body_file,
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0

        if args.command == "resolve-thread":
            result = run_resolve_thread(gh, args.pr, args.expected_head, args.thread_id)
            print(json.dumps(result, ensure_ascii=False))
            return 0

        if args.command == "react":
            result = run_react(
                gh,
                args.pr,
                args.expected_head,
                review_comment_id=args.review_comment_id,
                issue_comment_id=args.issue_comment_id,
                reaction=args.reaction,
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0

        if args.command == "audit-ready":
            result = run_audit_ready(
                gh,
                args.pr,
                expected_head=args.expected_head,
                dispositions_path=args.dispositions,
                mark_ready=args.mark_ready,
                run_cmd=cmd_runner,
            )
            print(json.dumps(result, ensure_ascii=False))
            passed = bool(result["ok"] and result["ready"] and (not args.mark_ready or result["readback_verified"]))
            return 0 if passed else 1

        raise OpsError("invalid_argument", f"Unknown command: {args.command}")
    except OpsError as error:
        print(json.dumps(error.to_dict(), ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
