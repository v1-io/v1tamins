#!/usr/bin/env python3
"""Read a GitHub pull request's review feedback and checks at one commit.

  pr_review.py ledger <pr> [<pr> ...]             print what is still open
  pr_review.py ready <pr> --expected-head <sha>   exit 0 only when nothing blocks it

<pr> is a number, URL or branch. Needs the GitHub CLI (gh), signed in. Both commands
only read, except that `ready --mark-ready` takes a draft out of draft.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
import sys
from urllib.parse import urlsplit

BODY_LIMIT = 8000
PR_FIELDS = "url,number,title,headRefOid,headRefName,baseRefName,isDraft,state,reviewDecision"
QUERY = """query($owner: String!, $repo: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) { pullRequest(number: $number) { headRefOid %s } } }"""
# Each query pages through one list, because gh follows a single cursor per call.
LISTS = {
    "threads": """list: reviewThreads(first: 50, after: $endCursor) {
      nodes { id isResolved isOutdated path line originalLine
        comments(first: 100) { totalCount nodes { fullDatabaseId state url body author { login } } } }
      pageInfo { hasNextPage endCursor } }""",
    "reviews": """list: reviews(first: 100, after: $endCursor) {
      nodes { state isMinimized url body author { login } commit { oid } }
      pageInfo { hasNextPage endCursor } }""",
    "comments": """list: comments(first: 100, after: $endCursor) {
      nodes { isMinimized url body createdAt author { login } }
      pageInfo { hasNextPage endCursor } }""",
    "checks": """commits(last: 1) { nodes { commit { oid statusCheckRollup {
      contexts(first: 50, after: $endCursor) {
        nodes { __typename
          ... on CheckRun { name status conclusion startedAt detailsUrl title summary text
            isRequired(pullRequestNumber: $number)
            checkSuite { app { slug } workflowRun { event workflow { name } } }
            annotations(first: 50) { totalCount
              nodes { annotationLevel path message title location { start { line } } } } }
          ... on StatusContext { context state description targetUrl createdAt
            isRequired(pullRequestNumber: $number) } }
        pageInfo { hasNextPage endCursor } } } } } }""",
}
CHECK_STATES = ("failed", "pending", "neutral", "skipped", "passed")


class Failed(Exception):
    """GitHub could not be read or changed as asked."""


def gh(*args):
    try:
        result = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8",
                                stdin=subprocess.DEVNULL, timeout=120)
    except FileNotFoundError as error:
        raise Failed("the GitHub CLI (gh) is not installed") from error
    except subprocess.TimeoutExpired as error:
        raise Failed(f"gh {args[0]} {args[1]} timed out") from error
    if result.returncode:
        raise Failed(f"gh {args[0]} {args[1]}: {result.stderr.strip() or f'exit {result.returncode}'}")
    return result.stdout


def find(target):
    pr = json.loads(gh("pr", "view", target, "--json", PR_FIELDS))
    url = urlsplit(pr["url"])
    owner, repo = url.path.split("/")[1:3]
    return {**pr, "host": url.netloc, "owner": owner, "repo": repo}


def fetch(pr, name):
    """Return every item of one list. A list read across two commits is not usable."""
    pages = json.loads(gh("api", "graphql", "--hostname", pr["host"], "--paginate", "--slurp",
                          "-f", "query=" + QUERY % LISTS[name], "-f", "owner=" + pr["owner"],
                          "-f", "repo=" + pr["repo"], "-F", f"number={pr['number']}"))
    items = []
    for page in pages:
        data = page["data"]["repository"]["pullRequest"]
        heads = {pr["headRefOid"], data["headRefOid"]}
        if name == "checks":
            commit = data["commits"]["nodes"][0]["commit"]
            heads.add(commit["oid"])
            data["list"] = (commit["statusCheckRollup"] or {}).get("contexts", {"nodes": []})
        if len(heads) > 1:
            raise Failed("the head moved while it was being read, so run this again")
        items += data["list"]["nodes"]
    return items


def author(item):
    return (item["author"] or {"login": "deleted user"})["login"]


def describe_check(node):
    if node["__typename"] == "StatusContext":
        state = {"SUCCESS": "passed", "PENDING": "pending", "EXPECTED": "pending"}.get(node["state"], "failed")
        return {"id": f"{node['context']} (status)", "state": state, "result": node["state"],
                "required": node["isRequired"], "url": node["targetUrl"], "started": node["createdAt"],
                "output": "" if state == "passed" else node["description"] or "",
                "annotations": [], "more_annotations": 0}
    suite, notes = node["checkSuite"], node["annotations"]
    run = suite["workflowRun"]
    done = node["status"] == "COMPLETED"
    state = {"SUCCESS": "passed", "NEUTRAL": "neutral", "SKIPPED": "skipped"}.get(node["conclusion"], "failed")
    return {
        "id": f"{run['workflow']['name']} / {node['name']} ({run['event']})" if run
              else f"{node['name']} ({(suite['app'] or {'slug': 'app'})['slug']})",
        "state": state if done else "pending", "result": node["conclusion"] if done else node["status"],
        "required": node["isRequired"], "url": node["detailsUrl"], "started": node["startedAt"],
        "output": "\n\n".join(filter(None, (node["title"], node["summary"], node["text"]))),
        "annotations": [{"path": note["path"], "line": note["location"]["start"]["line"],
                         "level": note["annotationLevel"], "title": note["title"], "message": note["message"]}
                        for note in notes["nodes"]],
        "more_annotations": notes["totalCount"] - len(notes["nodes"]),
    }


def latest(checks):
    """Drop each run that a later run of the same check replaced."""
    def started(check):
        return check["started"] or ("queued" if check["state"] == "pending" else "")  # Sorts after any date.

    newest = {}
    for check in checks:
        newest[check["id"]] = max(newest.get(check["id"], ""), started(check))
    return [check for check in checks if started(check) == newest[check["id"]]]


def collect(target):
    pr = find(target)
    with ThreadPoolExecutor() as pool:
        found = dict(zip(LISTS, pool.map(lambda name: fetch(pr, name), LISTS)))
    threads = []
    for thread in found["threads"]:
        # A pending comment is the reader's own unsent draft.
        comments = [item for item in thread["comments"]["nodes"] if item["state"] != "PENDING"]
        if comments:
            threads.append({
                "id": thread["id"], "resolved": thread["isResolved"], "outdated": thread["isOutdated"],
                "path": thread["path"], "line": thread["line"] or thread["originalLine"],
                "url": comments[0]["url"], "reply_to": comments[0]["fullDatabaseId"],
                "comments": [{"author": author(item), "url": item["url"], "body": item["body"]} for item in comments],
                "more_comments": thread["comments"]["totalCount"] - len(thread["comments"]["nodes"]),
            })
    return {
        "pr": pr, "threads": threads,
        "reviews": [{"author": author(item), "state": item["state"], "url": item["url"], "body": item["body"],
                     "commit": (item["commit"] or {"oid": None})["oid"], "minimized": item["isMinimized"]}
                    for item in found["reviews"] if item["state"] != "PENDING" and item["body"].strip()],
        "comments": [{"author": author(item), "created": item["createdAt"], "url": item["url"],
                      "body": item["body"], "minimized": item["isMinimized"]} for item in found["comments"]],
        "checks": latest([describe_check(node) for node in found["checks"]]),
    }


def only_open(ledger):
    """Drop what GitHub already shows as settled, and count it."""
    shown = {**ledger, "threads": [item for item in ledger["threads"] if not item["resolved"]]}
    for name in ("reviews", "comments"):
        shown[name] = [item for item in ledger[name] if not item["minimized"]]
    shown["hidden"] = {
        "resolved_threads": len(ledger["threads"]) - len(shown["threads"]),
        "minimized_comments": sum(len(ledger[name]) - len(shown[name]) for name in ("reviews", "comments")),
    }
    return shown


def quote(text):
    """Quote someone else's text, so it can't be mistaken for this report."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()  # GitHub hides these from readers too.
    if len(text) > BODY_LIMIT:
        text = text[:BODY_LIMIT].rstrip() + "\n[… cut here, open the link for the rest]"
    return "\n".join(f"> {line}".rstrip() for line in text.splitlines())


def place(item):
    return f"{item['path']}:{item['line']}" if item["line"] else item["path"]


def render(ledger):
    pr = ledger["pr"]
    out = [f"# {pr['owner']}/{pr['repo']}#{pr['number']}: {pr['title']}", pr["url"],
           f"Head {pr['headRefOid']}, {pr['headRefName']} into {pr['baseRefName']}, "
           f"{'draft' if pr['isDraft'] else pr['state'].lower()}, review decision {pr['reviewDecision'] or 'none'}"]
    if "hidden" in ledger:
        out.append("Hidden: {resolved_threads} resolved threads and {minimized_comments} minimized comments. "
                   "Show them with --all.".format(**ledger["hidden"]))
    out.append(f"\n## Threads: {len(ledger['threads'])}")
    for thread in ledger["threads"]:
        flags = [name for name in ("resolved", "outdated") if thread[name]]
        out += [f"\n### {place(thread)}" + (f" ({', '.join(flags)})" if flags else ""),
                f"Thread {thread['id']}, reply to comment {thread['reply_to']}, {thread['url']}"]
        for comment in thread["comments"]:
            out += [f"**{comment['author']}:**", quote(comment["body"])]
        if thread["more_comments"]:
            out.append(f"{thread['more_comments']} more comments, open the link to read them.")
    out.append(f"\n## Reviews: {len(ledger['reviews'])}")
    for review in ledger["reviews"]:
        out += [f"\n**{review['author']}** {review['state']} at {(review['commit'] or 'an unknown commit')[:12]}, "
                f"{review['url']}", quote(review["body"])]
    out.append(f"\n## Comments: {len(ledger['comments'])}")
    for comment in ledger["comments"]:
        out += [f"\n**{comment['author']}** {comment['created']}, {comment['url']}", quote(comment["body"])]
    counts = [(state, [check for check in ledger["checks"] if check["state"] == state])
              for state in CHECK_STATES]
    out.append("\n## Checks: " + (", ".join(f"{len(found)} {state}" for state, found in counts if found) or "none"))
    for state, found in counts:
        quiet = [check for check in found if state in ("passed", "skipped")
                 and not (check["output"].strip() or check["annotations"])]
        for check in found:
            if check in quiet:
                continue
            out.append(f"\n- **{state}** {check['id']}{', required' if check['required'] else ''}, "
                       f"{check['result']}, {check['url'] or 'no link'}")
            if check["output"].strip():
                out.append(quote(check["output"]))
            for note in check["annotations"]:
                out += [f"  - {place(note)} {note['level']}",
                        quote("\n".join(filter(None, (note["title"], note["message"]))))]
            if check["more_annotations"]:
                out.append(f"  {check['more_annotations']} more annotations, open the link to read them.")
        if quiet:
            out.append(f"\n{state.capitalize()}: " + "; ".join(sorted(
                {check["id"] + (" [required]" if check["required"] else "") for check in quiet})))
    return "\n".join(out)


def find_blockers(ledger, expected_head):
    """List what stands between this PR and review. Only some of it can be accepted with a reason."""
    pr, blockers = ledger["pr"], []

    def block(identifier, why, url=None, can_allow=True):
        blockers.append({"id": identifier, "why": why, "url": url or pr["url"], "can_allow": can_allow})

    if pr["headRefOid"] != expected_head:
        block("head", f"the head is now {pr['headRefOid']}", can_allow=False)
    if pr["state"] != "OPEN":
        block("state", f"the PR is {pr['state'].lower()}", can_allow=False)
    if not ledger["checks"]:
        block("no-checks", "no checks reported: they may not have started, a merge conflict may be "
                           "holding them back, or the repository may have none")
    for check in ledger["checks"]:
        kind = "required check" if check["required"] else "check"
        if check["state"] in ("failed", "pending"):
            block(check["id"], f"{kind} {check['state']} ({check['result']})", check["url"], not check["required"])
        elif check["state"] == "skipped" and check["required"]:
            block(check["id"], "required check was skipped", check["url"])
    for thread in ledger["threads"]:
        if not thread["resolved"]:
            block(thread["id"], f"unresolved {'outdated ' if thread['outdated'] else ''}thread on {place(thread)}",
                  thread["url"])
    return blockers


def ready(args):
    ledger = collect(args.pr)
    pr, reasons = ledger["pr"], dict(args.allow)
    blockers = find_blockers(ledger, args.expected_head)
    allowed = [{**item, "reason": reasons[item["id"]]} for item in blockers
               if item["can_allow"] and item["id"] in reasons]
    left = [item for item in blockers if not (item["can_allow"] and item["id"] in reasons)]
    talk = only_open(ledger)
    result = {
        "ready": not left, "url": pr["url"], "head": pr["headRefOid"], "draft": pr["isDraft"],
        "review_decision": pr["reviewDecision"] or None, "blockers": left, "allowed": allowed,
        # GitHub can't mark these as handled, so a person or agent has to check them.
        "check_by_hand": {"review_summaries": len(talk["reviews"]), "comments": len(talk["comments"])},
    }
    if args.mark_ready and not left and pr["isDraft"]:
        try:
            gh("pr", "ready", pr["url"])
            after = find(pr["url"])
            if after["isDraft"] or after["headRefOid"] != args.expected_head:
                raise Failed(f"it reads back as draft={after['isDraft']} at {after['headRefOid']}")
            result["draft"] = False
        except Failed as error:
            result.update(ready=False, error=f"tried to take the PR out of draft, so check its state: {error}")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("ledger", help="print unresolved threads, reviews, comments and checks")
    command.add_argument("prs", nargs="+", metavar="pr")
    command.add_argument("--all", action="store_true", help="include resolved threads and minimized comments")
    command.add_argument("--json", action="store_true", help="print the full data instead of Markdown")
    command = commands.add_parser("ready", help="print what blocks the PR as JSON, and exit 0 only if nothing does")
    command.add_argument("pr")
    command.add_argument("--expected-head", required=True, metavar="SHA", help="full SHA the review work was done at")
    command.add_argument("--allow", nargs=2, action="append", default=[], metavar=("ID", "REASON"),
                         help="accept one blocker, by the id this command printed")
    command.add_argument("--mark-ready", action="store_true", help="take the PR out of draft if nothing blocks it")
    args = parser.parse_args(argv)

    if args.command == "ready":
        if not all(reason.strip() for _, reason in args.allow):
            parser.error("--allow needs a reason")
        try:
            result = ready(args)
        except Failed as error:
            result = {"ready": False, "error": str(error)}
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["ready"] else 1

    ledgers, failed = [], False
    for target in args.prs:
        try:
            ledger = collect(target)
            ledgers.append(ledger if args.all else only_open(ledger))
        except Failed as error:
            failed = True
            ledgers.append({"target": target, "error": str(error)})
    if args.json:
        print(json.dumps(ledgers, indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(f"# {ledger['target']}: could not be read\n{ledger['error']}" if "error" in ledger
                          else render(ledger) for ledger in ledgers))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
