#!/usr/bin/env python3
"""Read a GitHub pull request's review feedback and checks at one commit.

  pr_review.py ledger <pr> [<pr> ...]   print what is still open
  pr_review.py ready <pr> --expected-head <sha> --expected-feedback <fingerprint>
                                        exit 0 only when nothing blocks it

<pr> is a number, URL or branch. `ledger` prints the head, and the fingerprint when it hides
nothing, so use --all. Needs the GitHub CLI (gh), signed in. Both commands only read, except
that `ready --mark-ready` takes a draft out of draft.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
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
        comments(first: 100) { totalCount nodes { fullDatabaseId state isMinimized url body author { login } } } }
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
          ... on CheckRun { id databaseId name status conclusion startedAt detailsUrl permalink title summary text
            isRequired(pullRequestNumber: $number)
            checkSuite { id app { slug } workflowRun { runNumber event workflow { id name } } }
            annotations(first: 50) { totalCount
              nodes { annotationLevel path message rawDetails title location { start { line } } } } }
          ... on StatusContext { id context state description targetUrl createdAt
            isRequired(pullRequestNumber: $number) } }
        pageInfo { hasNextPage endCursor } } } } } }""",
}
# GitHub's list of checks leaves out a required check that hasn't reported. The branch's rules name it.
RULES = """query($owner: String!, $repo: String!, $branch: String!, $endCursor: String) {
  repository(owner: $owner, name: $repo) { ref(qualifiedName: $branch) {
    refUpdateRule { requiredStatusCheckContexts }
    rules(first: 100, after: $endCursor) {
      nodes { parameters { ... on RequiredStatusChecksParameters { requiredStatusChecks { context } } } }
      pageInfo { hasNextPage endCursor } } } } }"""
MOVED = "the head moved while it was being read, so run this again"
CHECK_STATES = ("failed", "pending", "neutral", "skipped", "passed")
# Code is matched first and kept, because a reviewer may be discussing an HTML comment.
CODE_OR_HIDDEN = re.compile(
    r"(^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\2[`~]*[ \t]*$|\Z)|(?<!`)(`+)(?!`).*?(?<!`)\3(?!`))"
    r"|<!--.*?-->(?:\s*<!--.*?-->)*", re.M | re.S)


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


def ask(pr, query, *variables):
    """Return every page of a query."""
    return json.loads(gh("api", "graphql", "--hostname", pr["host"], "--paginate", "--slurp", "-f", "query=" + query,
                         "-f", "owner=" + pr["owner"], "-f", "repo=" + pr["repo"], *variables))


def fetch(pr, name):
    """Return every item of one list. A list read across two commits is not usable."""
    items = []
    for page in ask(pr, QUERY % LISTS[name], "-F", f"number={pr['number']}"):
        data = page["data"]["repository"]["pullRequest"]
        heads = {pr["headRefOid"], data["headRefOid"]}
        if name == "checks":
            commit = data["commits"]["nodes"][0]["commit"]
            heads.add(commit["oid"])
            data["list"] = (commit["statusCheckRollup"] or {}).get("contexts", {"nodes": []})
        if len(heads) > 1:
            raise Failed(MOVED)
        items += data["list"]["nodes"]
    return items


def required_names(pr):
    """Return the names of the checks that have to pass before this PR can merge."""
    pull = json.loads(gh("api", f"repos/{pr['owner']}/{pr['repo']}/pulls/{pr['number']}", "--hostname", pr["host"]))
    if pull["head"]["sha"] != pr["headRefOid"]:
        raise Failed(MOVED)
    # GitHub holds every PR in a stack to the rules of the branch the whole stack targets.
    branch = (pull.get("stack") or pull)["base"]["ref"]
    names = set()
    for page in ask(pr, RULES, "-f", f"branch=refs/heads/{branch}"):
        ref = page["data"]["repository"]["ref"] or {}
        names.update((ref.get("refUpdateRule") or {}).get("requiredStatusCheckContexts") or [])
        for rule in (ref.get("rules") or {"nodes": []})["nodes"]:
            names.update(item["context"] for item in (rule["parameters"] or {}).get("requiredStatusChecks", []))
    return names


def describe_comment(node, **details):
    return {"author": (node["author"] or {"login": "deleted user"})["login"], **details,
            "url": node["url"], "body": node["body"], "minimized": node["isMinimized"]}


def describe_check(node):
    if node["__typename"] == "StatusContext":
        state = {"SUCCESS": "passed", "PENDING": "pending", "EXPECTED": "pending"}.get(node["state"], "failed")
        return {"id": node["id"], "name": f"{node['context']} (status)", "context": node["context"],
                "state": state, "result": node["state"], "required": node["isRequired"],
                "suite": None, "url": node["targetUrl"],
                "output": "" if state == "passed" else node["description"] or "",
                "annotations": [], "more_annotations": 0}
    suite, notes = node["checkSuite"], node["annotations"] or {"totalCount": 0, "nodes": []}
    run = suite["workflowRun"]
    done = node["status"] == "COMPLETED"
    state = {"SUCCESS": "passed", "NEUTRAL": "neutral", "SKIPPED": "skipped"}.get(node["conclusion"], "failed")
    return {
        "id": node["id"], "check_run_id": node["databaseId"], "context": node["name"],
        "name": f"{run['workflow']['name']} / {node['name']} ({run['event']})" if run
                else f"{node['name']} ({(suite['app'] or {'slug': 'app'})['slug']})",
        "state": state if done else "pending", "result": node["conclusion"] if done else node["status"],
        "required": node["isRequired"], "suite": suite["id"], "url": node["detailsUrl"] or node["permalink"],
        "output": "\n\n".join(filter(None, (node["title"], node["summary"], node["text"]))),
        "annotations": [{"path": note["path"], "line": note["location"]["start"]["line"],
                         "level": note["annotationLevel"], "title": note["title"], "message": note["message"],
                         "details": note["rawDetails"]}
                        for note in notes["nodes"]],
        "more_annotations": notes["totalCount"] - len(notes["nodes"]),
    }


def latest(nodes):
    """Drop each run that a later run of the same check replaced."""
    def same(node):
        if node["__typename"] == "StatusContext":
            return node["context"]
        run, app = node["checkSuite"]["workflowRun"], node["checkSuite"]["app"]
        # Two workflows can share a name, so compare their IDs.
        return node["name"], (run["workflow"]["id"], run["event"]) if run else app and app["slug"]

    def age(node):
        run = node.get("checkSuite", {}).get("workflowRun")
        if run:  # Its start time won't do, because a job in an older run can start after the newer run's job.
            return run["runNumber"]
        when = node.get("startedAt") or node.get("createdAt")
        return when or ("" if node["status"] == "COMPLETED" else "queued")  # "queued" sorts after any date.

    def suite(node):
        return same(node), node.get("checkSuite", node)["id"]

    newest = {}
    for node in nodes:
        newest[same(node)] = max(newest.get(same(node), age(node)), age(node))
    # GitHub lists only the newest attempt in a suite, so two checks there with one name are different jobs.
    current = {suite(node) for node in nodes if age(node) == newest[same(node)]}
    return [node for node in nodes if suite(node) in current]


def has_notes(check):
    return bool(check["output"].strip() or check["annotations"])


def fingerprint(ledger):
    """Sum up what people, bots and checks wrote, so `ready` can tell whether any of it is new since it was read."""
    threads = ledger["threads"]
    said = [*ledger["reviews"], *ledger["comments"], *(item for thread in threads for item in thread["comments"])]
    written = [(item["url"], item["body"]) for item in said]
    written += [(thread["id"], thread["more_comments"]) for thread in threads]
    # A check that passed can still carry a warning. One that failed counts even without notes, because it may be
    # a check that was accepted with --allow while it was pending.
    written += [(check["name"], check["state"], check["output"], check["annotations"], check["more_annotations"])
                for check in ledger["checks"]
                if check["state"] == "failed" or (check["state"] != "pending" and has_notes(check))]
    return hashlib.sha256(repr(sorted(map(repr, written))).encode()).hexdigest()[:12]


def collect(target):
    pr = find(target)
    with ThreadPoolExecutor() as pool:
        required = pool.submit(required_names, pr)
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
                "comments": [describe_comment(item) for item in comments],
                "more_comments": thread["comments"]["totalCount"] - len(thread["comments"]["nodes"]),
            })
    checks = [describe_check(node) for node in latest(found["checks"])]
    ledger = {
        "pr": pr, "threads": threads,
        "reviews": [describe_comment(item, state=item["state"], commit=(item["commit"] or {"oid": None})["oid"])
                    for item in found["reviews"] if item["state"] != "PENDING" and item["body"].strip()],
        "comments": [describe_comment(item, created=item["createdAt"]) for item in found["comments"]],
        "checks": checks,
        # Another app's check can share a required name, so count only what GitHub says is the required one.
        "not_reported": sorted(required.result() - {check["context"] for check in checks if check["required"]}),
    }
    return {**ledger, "fingerprint": fingerprint(ledger)}


def only_open(ledger):
    """Drop what GitHub already shows as settled, and count it."""
    def visible(items):
        return [item for item in items if not item["minimized"]]

    threads = [item for item in ledger["threads"] if not item["resolved"]]
    written = [ledger["reviews"], ledger["comments"], *(item["comments"] for item in threads)]
    hidden = {"resolved_threads": len(ledger["threads"]) - len(threads),
              "minimized_comments": sum(len(items) - len(visible(items)) for items in written)}
    return {
        **ledger, "reviews": visible(ledger["reviews"]), "comments": visible(ledger["comments"]),
        "threads": [{**item, "comments": visible(item["comments"])} for item in threads],
        # The fingerprint says that all of it was read, and a late reply can be on a resolved thread.
        "hidden": hidden, "fingerprint": None if any(hidden.values()) else ledger["fingerprint"],
    }


def quote(text, markdown=True):
    """Quote someone else's text, so it can't be mistaken for this report."""
    if markdown:  # GitHub hides HTML comments, so mark where one was.
        text = CODE_OR_HIDDEN.sub(lambda found: found[1] or "[hidden HTML comment]", text)
    text = text.strip()
    if len(text) > BODY_LIMIT:
        text = text[:BODY_LIMIT].rstrip() + "\n[… cut here, open the link for the rest]"
    return "\n".join(f"> {line}".rstrip() for line in text.splitlines())


def flat(text):
    """Keep someone else's name or path on one line, for the same reason."""
    return " ".join(text.split())


def place(item):
    return flat(f"{item['path']}:{item['line']}" if item["line"] else item["path"])


def render(ledger):
    pr = ledger["pr"]
    out = [f"# {pr['owner']}/{pr['repo']}#{pr['number']}: {flat(pr['title'])}", pr["url"],
           f"Head {pr['headRefOid']}, {pr['headRefName']} into {pr['baseRefName']}, "
           f"{'draft' if pr['isDraft'] else pr['state'].lower()}, review decision {pr['reviewDecision'] or 'none'}",
           f"Feedback fingerprint {ledger['fingerprint']}" if ledger["fingerprint"] else
           "Hidden: {resolved_threads} resolved threads and {minimized_comments} minimized comments. "
           "Add --all to see them and get the feedback fingerprint.".format(**ledger["hidden"])]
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
        commit = review["commit"][:12] if review["commit"] else "an unknown commit"
        out += [f"\n**{review['author']}** {review['state']} at {commit}, {review['url']}", quote(review["body"])]
    out.append(f"\n## Comments: {len(ledger['comments'])}")
    for comment in ledger["comments"]:
        out += [f"\n**{comment['author']}** {comment['created']}, {comment['url']}", quote(comment["body"])]
    counts = [(state, [check for check in ledger["checks"] if check["state"] == state])
              for state in CHECK_STATES]
    out.append("\n## Checks: " + (", ".join(f"{len(found)} {state}" for state, found in counts if found) or "none"))
    if ledger["not_reported"]:
        out.append("\nRequired but not reported: " + "; ".join(flat(name) for name in ledger["not_reported"]))
    for state, found in counts:
        quiet = set()
        for check in found:
            name = flat(check["name"])
            if state in ("passed", "skipped") and not has_notes(check):
                quiet.add(name + (" [required]" if check["required"] else ""))
                continue
            out.append(f"\n- **{state}** {name}{', required' if check['required'] else ''}, "
                       f"{check['result']}, {check['url'] or 'no link'}")
            if check["output"].strip():
                out.append(quote(check["output"]))
            for note in check["annotations"]:
                out += [f"  - {place(note)} {note['level']}",
                        quote("\n".join(filter(None, (note["title"], note["message"], note["details"]))), markdown=False)]
            if check["more_annotations"]:
                out.append(f"  {check['more_annotations']} more annotations. To read them: gh api --hostname {pr['host']} "
                           f"--paginate repos/{pr['owner']}/{pr['repo']}/check-runs/{check['check_run_id']}/annotations")
        if quiet:
            out.append(f"\n{state.capitalize()}: " + "; ".join(sorted(quiet)))
    return "\n".join(out)


def find_blockers(ledger, expected_head, expected_feedback):
    """List what stands between this PR and review. Only some of it can be accepted with a reason."""
    pr, blockers = ledger["pr"], []
    passed = {(check["suite"], check["context"]) for check in ledger["checks"] if check["state"] == "passed"}

    def block(identifier, why, url=None, can_allow=True):
        blockers.append({"id": identifier, "why": why, "url": url or pr["url"], "can_allow": can_allow})

    if pr["headRefOid"] != expected_head:
        block("head", f"the head is now {pr['headRefOid']}", can_allow=False)
    if pr["state"] != "OPEN":
        block("state", f"the PR is {pr['state'].lower()}", can_allow=False)
    if ledger["fingerprint"] != expected_feedback:
        block("feedback", "the feedback changed after you read it, so read `ledger --all` again", can_allow=False)
    if not ledger["checks"]:
        block("no-checks", "no checks reported: they may not have started, a merge conflict may be "
                           "holding them back, or the repository may have none")
    for check in ledger["checks"]:
        name = f"{'required ' if check['required'] else ''}check {check['name']}"
        if check["state"] in ("failed", "pending"):
            block(check["id"], f"{name} {check['state']} ({check['result']})", check["url"], not check["required"])
        # A workflow can hold two jobs with one name, of which only one runs.
        elif check["state"] == "skipped" and check["required"] and (check["suite"], check["context"]) not in passed:
            block(check["id"], f"{name} was skipped", check["url"])
    for name in ledger["not_reported"]:
        block(f"not-reported: {name}", f"required check {name} has not reported on this commit")
    for thread in ledger["threads"]:
        if not thread["resolved"]:
            block(thread["id"], f"unresolved {'outdated ' if thread['outdated'] else ''}thread on {place(thread)}",
                  thread["url"])
    return blockers


def ready(args):
    ledger = collect(args.pr)
    pr, reasons = ledger["pr"], dict(args.allow)
    blockers = find_blockers(ledger, args.expected_head, args.expected_feedback)
    allowed, left = [], []
    for item in blockers:
        if item["can_allow"] and item["id"] in reasons:
            allowed.append({**item, "reason": reasons[item["id"]]})
        else:
            left.append(item)
    result = {
        "ready": not left, "url": pr["url"], "head": pr["headRefOid"], "draft": pr["isDraft"],
        "review_decision": pr["reviewDecision"] or None, "blockers": left, "allowed": allowed,
    }
    if args.mark_ready and not left and pr["isDraft"]:
        try:
            gh("pr", "ready", pr["url"])
            after = find(pr["url"])
            if (after["isDraft"], after["state"], after["headRefOid"]) != (False, "OPEN", args.expected_head):
                raise Failed(f"it reads back as draft={after['isDraft']}, {after['state']} at {after['headRefOid']}")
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
    command.add_argument("--json", action="store_true", help="print uncut text, with hidden HTML comments, as JSON")
    command = commands.add_parser("ready", help="print what blocks the PR as JSON, and exit 0 only if nothing does")
    command.add_argument("pr")
    command.add_argument("--expected-head", required=True, metavar="SHA", help="full SHA the review work was done at")
    command.add_argument("--expected-feedback", required=True, metavar="FINGERPRINT",
                         help="what `ledger --all` printed when you last read the feedback")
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

    ledgers = []
    for target in args.prs:
        try:
            ledger = collect(target)
            ledgers.append(ledger if args.all else only_open(ledger))
        except Failed as error:
            ledgers.append({"target": target, "error": str(error)})
    if args.json:
        print(json.dumps(ledgers, indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(f"# {ledger['target']}: could not be read\n{ledger['error']}" if "error" in ledger
                          else render(ledger) for ledger in ledgers))
    return 1 if any("error" in ledger for ledger in ledgers) else 0


if __name__ == "__main__":
    sys.exit(main())
