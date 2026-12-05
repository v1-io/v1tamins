#!/usr/bin/env python3
"""Offline unit tests for pr-review-ops.py."""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest


OPS_PATH = (
    Path(__file__).resolve().parents[1]
    / "plugins/v1tamins/skills/v1-address-review/scripts/pr-review-ops.py"
)
_spec = importlib.util.spec_from_file_location("pr_review_ops", OPS_PATH)
ops = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ops)
ledger = ops.ledger

SHA = "a" * 40
SHA_MOVED = "b" * 40
REPO = "example/widgets"
URL = f"https://github.com/{REPO}"
PR_URL = f"{URL}/pull/1"
GHE_REPO = "example/gadgets"
GHE_PR_URL = f"https://github.example/{GHE_REPO}/pull/7"


def pr_state(url=PR_URL, head=SHA, is_draft=True):
    return {
        "url": url,
        "number": int(url.split("/")[-1]),
        "title": "Refine widgets",
        "headRefOid": head,
        "headRefName": "refine-widgets",
        "baseRefName": "main",
        "isDraft": is_draft,
    }


def connection(nodes, cursor=None):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}}


def make_thread(thread_id, *comment_ids, resolved=False, outdated=False):
    return {
        "id": thread_id,
        "isResolved": resolved,
        "isOutdated": outdated,
        "comments": connection([{"databaseId": str(cid)} for cid in comment_ids]),
    }


def make_comment(comment_id, body, **extra):
    return {
        "id": comment_id,
        "html_url": f"{PR_URL}#comment-{comment_id}",
        "body": body,
        "user": {"login": "reviewer"},
        **extra,
    }


def make_check(run_id, name="CI", status="completed", conclusion="success", **output):
    return {
        "id": run_id,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "details_url": f"{URL}/runs/{run_id}",
        "output": {"title": None, "summary": None, "text": None, **output},
    }


class FakeGH:
    """Offline mock for gh JSON and command calls."""

    def __init__(self):
        self.json_calls = []
        self.cmd_calls = []
        self.actor = "octocat"
        self.pr_view_queue = []
        self.default_head = SHA
        self.is_draft = True
        self.reply_response = {"id": 9001, "html_url": f"{PR_URL}#discussion_r9001"}
        self.resolve_response = None
        self.reactions_pages = [[]]
        self.create_reaction_response = None
        self.threads = []
        self.line_comments = []
        self.issue_comments = []
        self.reviews = []
        self.check_runs = [make_check(70, name="Tests", status="completed", conclusion="success")]
        self.annotations_by_run = {}
        self.collection_error = None
        self.ready_transitions_draft = True
        self.ready_error = None

    def json_run(self, *args):
        self.json_calls.append(args)
        if args[:3] == ("repo", "view", "--json"):
            return {"nameWithOwner": REPO, "url": URL}

        if args[:2] == ("pr", "view"):
            pr_url = args[2]
            if self.pr_view_queue:
                nxt = self.pr_view_queue.pop(0)
                if isinstance(nxt, Exception):
                    raise nxt
                return nxt
            return pr_state(url=pr_url, head=self.default_head, is_draft=self.is_draft)

        if args[:2] == ("api", "graphql"):
            fields = self._parse_fields(args)
            query = fields.get("query", "")
            if "resolveReviewThread" in query:
                if self.resolve_response is not None:
                    return self.resolve_response
                return {
                    "data": {
                        "resolveReviewThread": {
                            "thread": {"id": fields["threadId"], "isResolved": True}
                        }
                    }
                }
            if self.collection_error == "graphql":
                raise ledger.LedgerError("GraphQL failed")
            return {
                "data": {
                    "repository": {
                        "pullRequest": {
                            "headRefOid": self.default_head,
                            "reviewThreads": connection(self.threads),
                        }
                    }
                }
            }

        if args[0] == "api":
            if len(args) >= 4 and args[3] == "user":
                return {"login": self.actor}

            method = "GET"
            if "--method" in args:
                method = args[args.index("--method") + 1]

            endpoint = self._find_endpoint(args)
            if method == "POST":
                if endpoint.endswith("/replies") or endpoint.endswith("/comments"):
                    return self.reply_response
                if endpoint.endswith("/reactions"):
                    if self.create_reaction_response is not None:
                        return self.create_reaction_response
                    fields = self._parse_fields(args)
                    return {
                        "id": 555,
                        "content": fields["content"],
                        "user": {"login": self.actor},
                    }
                raise AssertionError(f"Unexpected POST endpoint: {args}")

            if self.collection_error and self.collection_error in endpoint:
                raise ledger.LedgerError(f"gh api failed ({self.collection_error})")

            if "/reactions" in endpoint:
                return self.reactions_pages
            if "/pulls/1/comments" in endpoint:
                return [self.line_comments]
            if "/issues/1/comments" in endpoint:
                return [self.issue_comments]
            if "/pulls/1/reviews" in endpoint:
                return [self.reviews]
            if "/check-suites?" in endpoint:
                return {"total_count": len(self.check_runs), "check_suites": []}
            if "/check-runs?" in endpoint:
                return [{"check_runs": self.check_runs}]
            if "/annotations?" in endpoint:
                run_id = int(endpoint.split("/check-runs/")[1].split("/")[0])
                return [self.annotations_by_run.get(run_id, [])]
            raise AssertionError(f"Unhandled GET endpoint: {args}")

        raise AssertionError(f"Unhandled gh call: {args}")

    def cmd_run(self, *args):
        self.cmd_calls.append(args)
        if self.ready_error is not None:
            raise ops.OpsError("write_failed", self.ready_error)
        if args[:2] == ("pr", "ready") and self.ready_transitions_draft:
            self.is_draft = False
        return ""

    @staticmethod
    def _parse_fields(args):
        fields = {}
        i = 0
        while i < len(args):
            if args[i] in ("-f", "-F", "--raw-field") and i + 1 < len(args):
                key, value = args[i + 1].split("=", 1)
                fields[key] = value
                i += 2
            else:
                i += 1
        return fields

    @staticmethod
    def _find_endpoint(args):
        skip_next = False
        for token in args[1:]:
            if skip_next:
                skip_next = False
                continue
            if token in ("--hostname", "--method", "-H", "-f", "-F", "--raw-field"):
                skip_next = True
                continue
            if token.startswith("-"):
                continue
            return token
        raise AssertionError(f"No endpoint in {args}")


class PrReviewOpsTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeGH()
        self.github = ledger.GitHub(self.fake.json_run)

    def invoke(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ops.main(list(argv), github=self.github, run_cmd=self.fake.cmd_run)
        return code, out.getvalue(), err.getvalue()

    def write_json(self, payload):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(payload, tmp)
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        return tmp.name

    # --- describe-schema ---

    def test_describe_schema_matches_live_constants(self):
        for flag in (("describe-schema",), ("schema",), ("--describe-schema",)):
            with self.subTest(flag=flag):
                code, out, err = self.invoke(*flag)
                self.assertEqual((code, err), (0, ""))
                doc = json.loads(out)
                self.assertEqual(doc["tool"], "pr-review-ops")
                self.assertEqual(doc["dispositions"], list(ops.DISPOSITIONS))
                self.assertEqual(
                    doc["allowed_open_thread_dispositions"],
                    list(ops.ALLOWED_OPEN_THREAD_DISPOSITIONS),
                )
                self.assertEqual(doc["reactions"], list(ops.REACTIONS))
                self.assertEqual(doc["error_codes"], list(ops.ERROR_CODES))
                for name in ("describe-schema", "reply", "resolve-thread", "react", "audit-ready"):
                    self.assertIn(name, doc["subcommands"])
                self.assertIn("target", doc["subcommands"]["reply"]["output_fields"])
                self.assertIn("in_reply_to", doc["subcommands"]["reply"]["output_fields"])
                self.assertIn("comment_kind", doc["subcommands"]["react"]["output_fields"])
                self.assertIn("comment_id", doc["subcommands"]["react"]["output_fields"])
                self.assertTrue(doc["audit_ready_checks"])

    # --- reply ---

    def test_reply_inline_verifies_head_and_html_url(self):
        code, out, err = self.invoke(
            "reply", PR_URL, "--expected-head", SHA, "--comment-id", "123", "--body", "Fixed in latest commit."
        )
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(
            data,
            {
                "ok": True,
                "action": "reply",
                "pr": PR_URL,
                "head": SHA,
                "target": "inline",
                "url": f"{PR_URL}#discussion_r9001",
                "id": 9001,
                "in_reply_to": 123,
            },
        )
        post_calls = [c for c in self.fake.json_calls if "--method" in c and "POST" in c]
        self.assertEqual(len(post_calls), 1)
        self.assertIn(f"repos/{REPO}/pulls/1/comments/123/replies", post_calls[0])
        self.assertIn("body=Fixed in latest commit.", post_calls[0])

    def test_reply_pr_comment_from_file_uses_pr_host(self):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        tmp.write("Summary of fixes across findings.")
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))

        self.fake.reply_response = {"id": 42, "html_url": f"{GHE_PR_URL}#issuecomment-42"}
        code, out, err = self.invoke(
            "reply", GHE_PR_URL, "--expected-head", SHA, "--pr-comment", "--body-file", tmp.name
        )
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["target"], "pr_comment")
        self.assertEqual(data["id"], 42)
        post_calls = [c for c in self.fake.json_calls if "POST" in c]
        self.assertEqual(len(post_calls), 1)
        self.assertIn("github.example", post_calls[0])
        self.assertIn(f"repos/{GHE_REPO}/issues/7/comments", post_calls[0])

    def test_reply_fails_closed_on_head_mismatch_without_posting(self):
        self.fake.default_head = SHA_MOVED
        code, out, err = self.invoke(
            "reply", PR_URL, "--expected-head", SHA, "--comment-id", "123", "--body", "Fixed."
        )
        self.assertEqual((code, out), (1, ""))
        payload = json.loads(err)
        self.assertEqual(payload["ok"], False)
        self.assertEqual(payload["code"], "head_sha_mismatch")
        self.assertEqual(payload["expected_head"], SHA)
        self.assertEqual(payload["actual_head"], SHA_MOVED)
        self.assertFalse(any("POST" in call for call in self.fake.json_calls))

    def test_reply_fails_closed_when_html_url_missing(self):
        self.fake.reply_response = {"id": 9001}
        code, out, err = self.invoke(
            "reply", PR_URL, "--expected-head", SHA, "--pr-comment", "--body", "Fixed."
        )
        self.assertEqual((code, out), (1, ""))
        payload = json.loads(err)
        self.assertEqual(payload["code"], "write_unverified")

    def test_reply_fails_closed_when_head_unreadable(self):
        self.fake.pr_view_queue = [ledger.LedgerError("gh pr view failed (HTTP 500)")]
        code, out, err = self.invoke(
            "reply", PR_URL, "--expected-head", SHA, "--pr-comment", "--body", "Fixed."
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "head_unreadable")
        self.assertFalse(any("POST" in call for call in self.fake.json_calls))

    # --- resolve-thread ---

    def test_resolve_thread_succeeds_and_verifies_is_resolved(self):
        code, out, err = self.invoke(
            "resolve-thread", PR_URL, "--expected-head", SHA, "--thread-id", "PRRT_abc123"
        )
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            json.loads(out),
            {
                "ok": True,
                "action": "resolve_thread",
                "pr": PR_URL,
                "head": SHA,
                "thread_id": "PRRT_abc123",
                "is_resolved": True,
            },
        )

    def test_resolve_thread_fails_closed_on_sha_mismatch_or_unresolved_response(self):
        self.fake.default_head = SHA_MOVED
        code, out, err = self.invoke(
            "resolve-thread", PR_URL, "--expected-head", SHA, "--thread-id", "PRRT_abc123"
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "head_sha_mismatch")
        self.assertFalse(any(call[:2] == ("api", "graphql") for call in self.fake.json_calls))

        self.fake.default_head = SHA
        self.fake.resolve_response = {
            "data": {"resolveReviewThread": {"thread": {"id": "PRRT_abc123", "isResolved": False}}}
        }
        code, out, err = self.invoke(
            "resolve-thread", PR_URL, "--expected-head", SHA, "--thread-id", "PRRT_abc123"
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "write_unverified")

    # --- react ---

    def test_react_skips_when_actor_already_reacted(self):
        self.fake.reactions_pages = [
            [{"id": 1, "content": "+1", "user": {"login": "other"}}],
            [{"id": 2, "content": "+1", "user": {"login": "OctoCat"}}],
        ]
        code, out, err = self.invoke(
            "react", PR_URL, "--expected-head", SHA, "--review-comment-id", "77", "--reaction", "+1"
        )
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["status"], "skipped_already_present")
        self.assertEqual(data["actor"], "octocat")
        self.assertFalse(any("POST" in call for call in self.fake.json_calls))

    def test_react_creates_and_rechecks_head_before_post_including_minus_one(self):
        self.fake.reactions_pages = [[{"id": 1, "content": "+1", "user": {"login": "octocat"}}]]
        code, out, err = self.invoke(
            "react", PR_URL, "--expected-head", SHA, "--issue-comment-id", "88", "--reaction", "-1"
        )
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["status"], "created")
        self.assertEqual(data["reaction"], "-1")
        self.assertEqual(data["comment_kind"], "issue_comment")
        pr_views = [call for call in self.fake.json_calls if call[:2] == ("pr", "view")]
        self.assertEqual(len(pr_views), 2)
        post_calls = [call for call in self.fake.json_calls if "POST" in call]
        self.assertEqual(len(post_calls), 1)
        self.assertIn(f"repos/{REPO}/issues/comments/88/reactions", post_calls[0])

    def test_react_aborts_if_head_moves_before_post(self):
        self.fake.pr_view_queue = [
            pr_state(head=SHA, is_draft=True),
            pr_state(head=SHA_MOVED, is_draft=True),
        ]
        code, out, err = self.invoke(
            "react", PR_URL, "--expected-head", SHA, "--review-comment-id", "77", "--reaction", "+1"
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "head_sha_mismatch")
        self.assertFalse(any("POST" in call for call in self.fake.json_calls))

    def test_react_rejects_invalid_reaction(self):
        code, out, err = self.invoke(
            "react", PR_URL, "--expected-head", SHA, "--review-comment-id", "77", "--reaction", "heart"
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "invalid_argument")
        self.assertEqual(self.fake.json_calls, [])

    # --- audit-ready ---

    def test_audit_ready_clean_pr_and_mark_ready_with_readback(self):
        # Clean audit without --mark-ready
        code, out, err = self.invoke("audit-ready", PR_URL, "--expected-head", SHA)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertTrue(data["ready"])
        self.assertTrue(data["is_draft"])
        self.assertFalse(data["marked_ready"])
        self.assertFalse(data["readback_verified"])
        self.assertEqual(self.fake.cmd_calls, [])

        # Clean audit WITH --mark-ready on a draft PR
        code, out, err = self.invoke("audit-ready", PR_URL, "--expected-head", SHA, "--mark-ready")
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertTrue(data["ready"])
        self.assertFalse(data["is_draft"])
        self.assertTrue(data["marked_ready"])
        self.assertTrue(data["readback_verified"])
        self.assertEqual(self.fake.cmd_calls, [("pr", "ready", PR_URL)])

    def test_audit_ready_pending_or_failing_check_blocks_mark_ready(self):
        for status, conclusion, expected_kind in (
            ("in_progress", "", "pending_check"),
            ("completed", "failure", "failing_check"),
            ("completed", "timed_out", "failing_check"),
            ("completed", "cancelled", "failing_check"),
            ("completed", "action_required", "failing_check"),
            ("completed", "startup_failure", "failing_check"),
        ):
            with self.subTest(status=status, conclusion=conclusion):
                self.fake.cmd_calls.clear()
                self.fake.is_draft = True
                self.fake.check_runs = [
                    make_check(70, name="Build", status=status, conclusion=conclusion),
                ]
                code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
                self.assertEqual((code, err), (1, ""))
                data = json.loads(out)
                self.assertTrue(data["ok"])
                self.assertFalse(data["ready"])
                self.assertFalse(data["marked_ready"])
                self.assertEqual(data["audit_blockers"][0]["kind"], expected_kind)
                self.assertEqual(self.fake.cmd_calls, [])

    def test_audit_ready_neutral_and_skipped_checks_are_non_failing(self):
        self.fake.check_runs = [
            make_check(70, name="Tests", status="completed", conclusion="success"),
            make_check(71, name="Optional", status="completed", conclusion="neutral"),
            make_check(72, name="Docs", status="completed", conclusion="skipped"),
        ]
        code, out, err = self.invoke("audit-ready", PR_URL)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertEqual(data["checks_summary"]["passed"], 3)
        self.assertEqual([c["name"] for c in data["checks_summary"]["skipped"]], ["Docs"])
        self.assertIn("--required", data["checks_summary"]["note"])

    def test_audit_ready_superseded_failed_check_run_does_not_block_after_passing_rerun(self):
        self.fake.check_runs = [
            make_check(70, name="Tests", status="completed", conclusion="failure", title="Flaky timeout"),
            make_check(71, name="Tests", status="completed", conclusion="success"),
        ]
        self.fake.annotations_by_run[70] = [
            {
                "path": "app.py",
                "start_line": 10,
                "end_line": 10,
                "annotation_level": "failure",
                "title": "Flaky",
                "message": "Timeout on old run",
                "raw_details": "",
            }
        ]
        empty_disp = self.write_json({"items": []})
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", empty_disp)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertEqual(data["checks_summary"]["total"], 1)
        self.assertEqual(data["checks_summary"]["passed"], 1)
        self.assertEqual(data["checks_summary"]["failing"], [])
        self.assertEqual(len(data["checks_summary"]["superseded"]), 1)
        self.assertEqual(data["checks_summary"]["superseded"][0]["id"], 70)
        self.assertEqual(data["checks_summary"]["superseded"][0]["superseded_by"], 71)

        # Conversely, a newer failing run after an older passing run MUST still block.
        self.fake.check_runs = [
            make_check(70, name="Tests", status="completed", conclusion="success"),
            make_check(72, name="Tests", status="completed", conclusion="failure"),
        ]
        code, out, err = self.invoke("audit-ready", PR_URL)
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertEqual(data["audit_blockers"][0]["kind"], "failing_check")
        self.assertEqual(data["audit_blockers"][0]["id"], 72)

    def test_audit_ready_outdated_unresolved_thread_blocks_while_resolved_does_not(self):
        self.fake.threads = [
            make_thread("PRRT_resolved", 100, resolved=True, outdated=True),
            make_thread("PRRT_outdated_open", 101, resolved=False, outdated=True),
        ]
        self.fake.line_comments = [
            make_comment(100, "Already resolved comment", path="app.py", original_line=5),
            make_comment(101, "Still unresolved after push", path="app.py", original_line=15),
        ]
        # Outdated but unresolved thread MUST block!
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertEqual(len(data["open_threads"]), 1)
        self.assertEqual(data["open_threads"][0]["thread_id"], "PRRT_outdated_open")
        self.assertTrue(data["open_threads"][0]["is_outdated"])
        self.assertEqual(data["audit_blockers"][0]["kind"], "open_thread")
        self.assertEqual(self.fake.cmd_calls, [])

        # Explicitly holding the outdated thread with blocked + reason + reply passes (resolved thread needs no entry)
        held_disp = self.write_json(
            {
                "items": [
                    {
                        "id": 101,
                        "kind": "review_comment",
                        "disposition": "blocked",
                        "reply": f"{PR_URL}#comment-199",
                        "reason": "Waiting on reviewer confirmation after hunk moved.",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", held_disp)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertTrue(data["open_threads"][0]["intentionally_open"])

        # Once marked resolved, passes cleanly with no open threads!
        self.fake.threads = [
            make_thread("PRRT_resolved", 100, resolved=True, outdated=True),
            make_thread("PRRT_outdated_open", 101, resolved=True, outdated=True),
        ]
        code, out, err = self.invoke("audit-ready", PR_URL)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertEqual(data["open_threads"], [])

    def test_audit_ready_shared_aggregate_finding_ids_cannot_bypass_dispositions(self):
        aggregate_body = (
            "### Code Review\n"
            "`code-factory-rerun`\n\n"
            "### P1 — Critical\n"
            "#### Validate the widget\n"
            "**`widget.py:42`**\n"
            "Read the widget status.\n\n"
            "### P2 — High\n"
            "#### Bound the worker\n"
            "The worker is unbounded.\n"
        )
        self.fake.issue_comments = [
            make_comment(500, aggregate_body),
            make_comment(501, "Addressed both aggregate findings."),
        ]

        # (a) Dispositioning only the parent issue_comment leaves both aggregate_finding items blocking!
        parent_only = self.write_json(
            {
                "items": [
                    {
                        "id": 500,
                        "kind": "issue_comment",
                        "disposition": "already_fixed",
                        "reply": f"{PR_URL}#comment-501",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", parent_only)
        self.assertEqual((code, err), (1, ""))
        missing = [b for b in json.loads(out)["audit_blockers"] if b["kind"] == "missing_disposition"]
        self.assertEqual(len(missing), 2)
        self.assertTrue(all(b["item_kind"] == "aggregate_finding" for b in missing))

        # Untyped {"id": 500} also cannot silently satisfy shared-ID items!
        untyped_only = self.write_json(
            {
                "items": [
                    {
                        "id": 500,
                        "disposition": "valid",
                        "reply": f"{PR_URL}#comment-501",
                        "remediation": "Fixed",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", untyped_only)
        self.assertEqual((code, err), (1, ""))
        missing = [b for b in json.loads(out)["audit_blockers"] if b["kind"] == "missing_disposition"]
        self.assertEqual(len(missing), 3)

        # (b) Dispositioning parent + only 1 of 2 aggregate_finding items leaves the 2nd blocking!
        one_finding = self.write_json(
            {
                "items": [
                    {
                        "id": 500,
                        "kind": "issue_comment",
                        "disposition": "already_fixed",
                        "reply": f"{PR_URL}#comment-501",
                    },
                    {
                        "id": 500,
                        "kind": "aggregate_finding",
                        "path": "widget.py",
                        "line": 42,
                        "disposition": "valid",
                        "reply": f"{PR_URL}#comment-501",
                        "remediation": "Added widget validation",
                    },
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", one_finding)
        self.assertEqual((code, err), (1, ""))
        missing = [b for b in json.loads(out)["audit_blockers"] if b["kind"] == "missing_disposition"]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["title"], "Bound the worker")

        # (c) Dispositioning parent + both distinct aggregate_finding items passes cleanly!
        both_findings = self.write_json(
            {
                "items": [
                    {
                        "id": 500,
                        "kind": "issue_comment",
                        "disposition": "already_fixed",
                        "reply": f"{PR_URL}#comment-501",
                    },
                    {
                        "id": 500,
                        "kind": "aggregate_finding",
                        "path": "widget.py",
                        "line": 42,
                        "disposition": "valid",
                        "reply": f"{PR_URL}#comment-501",
                        "remediation": "Added widget validation",
                    },
                    {
                        "id": 500,
                        "kind": "aggregate_finding",
                        "title": "Bound the worker",
                        "disposition": "invalid",
                        "reply": f"{PR_URL}#comment-501",
                    },
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", both_findings)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertEqual(data["audit_blockers"], [])

    def test_audit_ready_shared_annotation_ids_require_distinct_entries(self):
        self.fake.check_runs = [make_check(70, name="Lint", status="completed", conclusion="success")]
        self.fake.annotations_by_run[70] = [
            {
                "path": "a.py",
                "start_line": 10,
                "end_line": 10,
                "annotation_level": "warning",
                "title": "Unused var",
                "message": "x is unused",
                "raw_details": "",
            },
            {
                "path": "b.py",
                "start_line": 20,
                "end_line": 20,
                "annotation_level": "warning",
                "title": "Unused var",
                "message": "y is unused",
                "raw_details": "",
            },
        ]
        # Bare (kind, id) without disambiguator cannot satisfy 2 annotations
        bare = self.write_json(
            {
                "items": [
                    {
                        "id": 70,
                        "kind": "annotation",
                        "disposition": "invalid",
                        "reply": f"{PR_URL}#comment-900",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", bare)
        self.assertEqual((code, err), (1, ""))
        missing = [b for b in json.loads(out)["audit_blockers"] if b["kind"] == "missing_disposition"]
        self.assertEqual(len(missing), 2)

        # Disambiguating by ordinal (or path/line) satisfies both one-to-one
        distinct = self.write_json(
            {
                "items": [
                    {
                        "id": 70,
                        "kind": "annotation",
                        "ordinal": 1,
                        "disposition": "invalid",
                        "reply": f"{PR_URL}#comment-900",
                    },
                    {
                        "id": 70,
                        "kind": "annotation",
                        "path": "b.py",
                        "line": 20,
                        "disposition": "valid",
                        "reply": f"{PR_URL}#comment-900",
                        "remediation": "Removed unused variable y",
                    },
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", distinct)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(json.loads(out)["ready"])

    def test_load_dispositions_rejects_non_dict_object_map_values(self):
        for bad_value in ("valid", None, 123, []):
            with self.subTest(bad_value=bad_value):
                bad_file = self.write_json({"items": {"101": bad_value}})
                code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", bad_file)
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(json.loads(err)["code"], "invalid_dispositions")

    def test_audit_ready_open_thread_blocks_without_allowed_disposition(self):
        self.fake.threads = [make_thread("PRRT_open1", 101)]
        self.fake.line_comments = [make_comment(101, "Please rename this helper.", path="app.py", line=12)]

        # Without dispositions -> blocked
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertEqual(data["open_threads"][0]["intentionally_open"], False)
        self.assertEqual(data["audit_blockers"][0]["kind"], "open_thread")
        self.assertEqual(self.fake.cmd_calls, [])

        # With valid disposition (resolvable thread left open!) -> still blocked
        disp_valid = self.write_json(
            {
                "items": [
                    {
                        "id": 101,
                        "disposition": "valid",
                        "reply": f"{PR_URL}#comment-102",
                        "remediation": "Renamed helper in abc123",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", disp_valid)
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertTrue(any(b["kind"] == "open_thread" for b in data["audit_blockers"]))

    def test_audit_ready_blocked_open_thread_allowed_while_undispositioned_items_fail(self):
        self.fake.threads = [make_thread("PRRT_open1", 101, 102)]
        self.fake.line_comments = [
            make_comment(101, "Should this API return 409?", path="app.py", line=20),
            make_comment(102, "Could not verify — awaiting contract confirmation.", path="app.py", line=20, in_reply_to_id=101),
        ]
        self.fake.issue_comments = [make_comment(201, "Also check retry backoff.")]

        # Only comment 101 is dispositioned; issue comment 201 is undispositioned -> must fail closed!
        partial_disp = self.write_json(
            {
                "items": [
                    {
                        "id": 101,
                        "disposition": "blocked",
                        "reply": f"{PR_URL}#comment-102",
                        "reason": "Waiting on reviewer confirmation of HTTP 409 contract.",
                    }
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", partial_disp)
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertEqual(data["open_threads"][0]["intentionally_open"], True)
        self.assertTrue(
            any(b["kind"] == "missing_disposition" and b["item_id"] == 201 for b in data["audit_blockers"])
        )

        # Now disposition 201 properly -> passes! (and reply comment 102 is auto-recognized as the reply URL)
        full_disp = self.write_json(
            {
                "items": [
                    {
                        "id": 101,
                        "disposition": "blocked",
                        "reply": f"{PR_URL}#comment-102",
                        "reason": "Waiting on reviewer confirmation of HTTP 409 contract.",
                    },
                    {
                        "id": 201,
                        "disposition": "invalid",
                        "reply": f"{PR_URL}#comment-202",
                    },
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", full_disp)
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertEqual(data["audit_blockers"], [])

    def test_audit_ready_rejects_missing_reply_or_unaddressed_valid_item(self):
        self.fake.issue_comments = [
            make_comment(201, "Fix null check"),
            make_comment(202, "Drop unused import"),
        ]
        disp = self.write_json(
            {
                "items": [
                    {"id": 201, "disposition": "valid", "reply": f"{PR_URL}#comment-300"},
                    {"id": 202, "disposition": "invalid", "reply": ""},
                ]
            }
        )
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", disp)
        self.assertEqual((code, err), (1, ""))
        blockers = json.loads(out)["audit_blockers"]
        kinds = {b["kind"] for b in blockers}
        self.assertIn("unaddressed_item", kinds)
        self.assertIn("missing_reply", kinds)

    def test_audit_ready_mark_ready_fails_closed_when_readback_still_draft_or_head_moved(self):
        # Case 1: gh pr ready runs, but readback still reports isDraft: true
        self.fake.ready_transitions_draft = False
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, out), (1, ""))
        payload = json.loads(err)
        self.assertEqual(payload["code"], "readback_unverified")
        self.assertEqual(payload["is_draft"], True)

        # Case 2: head moved before post-ready readback
        self.fake.ready_transitions_draft = True
        self.fake.is_draft = True
        self.fake.pr_view_queue = [
            pr_state(head=SHA, is_draft=True),       # initial live state
            pr_state(head=SHA, is_draft=True),       # ledger metadata start
            pr_state(head=SHA, is_draft=True),       # ledger metadata end
            pr_state(head=SHA_MOVED, is_draft=False),  # post-ready readback sees moved head!
        ]
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, out), (1, ""))
        payload = json.loads(err)
        self.assertEqual(payload["code"], "readback_unverified")
        self.assertEqual(payload["expected_head"], SHA)
        self.assertEqual(payload["actual_head"], SHA_MOVED)

    def test_audit_ready_collection_error_fails_closed(self):
        self.fake.collection_error = "graphql"
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "collection_failed")
        self.assertEqual(self.fake.cmd_calls, [])

    def test_numeric_pr_resolves_via_current_repo(self):
        code, out, err = self.invoke("audit-ready", "1")
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["pr"], PR_URL)
        self.assertTrue(any(call[:2] == ("repo", "view") for call in self.fake.json_calls))

    def test_audit_ready_mark_ready_on_already_open_pr_skips_ready_but_runs_readback(self):
        self.fake.is_draft = False
        code, out, err = self.invoke("audit-ready", PR_URL, "--mark-ready")
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertTrue(data["ready"])
        self.assertFalse(data["is_draft"])
        self.assertFalse(data["marked_ready"])
        self.assertTrue(data["readback_verified"])
        self.assertEqual(self.fake.cmd_calls, [])
        pr_views = [call for call in self.fake.json_calls if call[:2] == ("pr", "view")]
        self.assertEqual(pr_views[-1], ("pr", "view", PR_URL, "--json", "number,url,headRefOid,isDraft"))

    def test_audit_ready_expected_head_mismatch_and_invalid_dispositions_fail_closed(self):
        self.fake.default_head = SHA_MOVED
        code, out, err = self.invoke("audit-ready", PR_URL, "--expected-head", SHA)
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "head_sha_mismatch")
        self.assertFalse(any(call[:2] == ("api", "graphql") for call in self.fake.json_calls))

        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", "/nonexistent/dispositions.json")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "invalid_dispositions")

    def test_audit_ready_passing_check_with_output_requires_disposition(self):
        self.fake.check_runs = [
            make_check(70, name="Lint", status="completed", conclusion="success", title="1 advisory", summary="Prefer X"),
        ]
        empty_disp = self.write_json({"items": []})
        code, out, err = self.invoke("audit-ready", PR_URL, "--dispositions", empty_disp)
        self.assertEqual((code, err), (1, ""))
        blockers = json.loads(out)["audit_blockers"]
        self.assertEqual(blockers[0]["kind"], "missing_disposition")
        self.assertEqual(blockers[0]["item_kind"], "check_run")

    def test_react_fails_closed_when_response_actor_or_content_mismatches(self):
        self.fake.create_reaction_response = {
            "id": 555,
            "content": "-1",
            "user": {"login": "someone-else"},
        }
        code, out, err = self.invoke(
            "react", PR_URL, "--expected-head", SHA, "--review-comment-id", "77", "--reaction", "+1"
        )
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(json.loads(err)["code"], "write_unverified")


if __name__ == "__main__":
    unittest.main()
