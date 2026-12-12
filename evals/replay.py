"""Small, synthetic GitHub data sets. Only the gh subprocess boundary is replaced."""

import json
import re
import subprocess
from typing import Any

from .tasks import AFTER, HEAD, ISSUE_NUMBER, ISSUE_URL, PR_NUMBER, PR_URL, REPO, URL

type Node = dict[str, Any]
PATCH = "@@ -41,3 +41,3 @@\n def offset(x):\n-    return x\n+    return clamp(x)\n # end"


def timestamp(i: int) -> str:
    return f"2026-08-01T00:{i // 60:02}:{i % 60:02}Z"


def comment(i: int, body: str) -> Node:
    return {
        "__typename": "IssueComment",
        "id": f"IC_{i:03}",
        "createdAt": timestamp(i),
        "body": body,
        "author": {"login": "bob"},
        "url": f"{ISSUE_URL}#issuecomment-{i}",
    }


def thread(i: int, scene: str) -> Node:
    number = 1 if scene == "many" else i
    path = "src/lib.py" if scene == "diff" else f"src/unit_{i:03}.py"
    outdated = scene == "history" and i in {1, 2}
    resolved = (scene == "history" and i > 12) or (scene == "many" and i not in {1, 100, 105})
    messages = [f"Check boundary {i:03} on empty input."]
    if scene == "deep":
        messages = [f"message-{j:03}" for j in range(1, 102)]
        messages[0] += " Check boundary 001"
        messages[-1] += " verified final patch"
    elif i == 1:
        messages.extend(["I tested on ARM.", "Confirmed, fixed in 63bd."])
    comments = []
    for j, body in enumerate(messages, start=1):
        db_id = i * 900 + j
        comments.append(
            {
                "__typename": "PullRequestReviewComment",
                "id": f"PRRC_{db_id}",
                "databaseId": db_id,
                "url": f"{PR_URL}#discussion_r{db_id}",
                "path": path,
                "line": None if outdated else 42,
                "originalLine": 42,
                "diffHunk": PATCH,
                "outdated": outdated,
                "body": body,
                "author": {"login": "bob" if j % 2 else "alice"},
                "createdAt": "2026-08-09T11:56:00Z" if scene == "follow" and j == 3 else timestamp(i * 3 + j),
                "pullRequestReview": {"id": f"PRR_{number:03}"},
            }
        )
    return {
        "id": f"PRRT_{i:03}",
        "__typename": "PullRequestReviewThread",
        "path": path,
        "isResolved": resolved,
        "isOutdated": outdated,
        "diffSide": "RIGHT",
        "line": None if outdated else 42,
        "originalLine": 42,
        "comments": comments,
    }


def history(scene: str) -> list[Node]:
    if scene == "minimized":
        return [{**comment(1, "private draft"), "isMinimized": True, "minimizedReason": "OUTDATED"}]
    if scene == "noisy":
        bot = comment(2, "BOT-LOG-LINE\n" * 350)
        bot["author"] = {"login": "report-bot"}
        return [comment(1, "Investigating."), bot, comment(3, "已定位到空输入")]
    if scene == "details":
        return [comment(1, "<details><summary>Reproducer</summary>\npython demo.py --empty\n</details>")]
    if scene == "edited":
        return [
            {**comment(1, "复现步骤已更新\npython -m demo"), "lastEditedAt": "2026-08-09T09:00:00Z"},
            comment(2, "unrelated old note"),
            {**comment(3, "exact cutoff"), "createdAt": AFTER},
        ]
    if scene in {"overlap", "long-issue"}:
        return [comment(i, f"audited event {i:02}") for i in range(1, 9 if scene == "overlap" else 32)]
    if scene in {"history", "many", "diff", "follow", "deep"}:
        events = [comment(i, "unrelated old note") for i in range(1, 67 if scene == "history" else 3)]
        positions = [6, 8, 9, 11, 14, 27, 28, 31, 36, 40, 41, 44, 54, 55, 58] if scene == "history" else [2]
        for i, pos in enumerate(positions, start=1):
            events[pos - 1] = {
                "__typename": "PullRequestReview",
                "submittedAt": timestamp(pos),
                "id": f"PRR_{i:03}",
                "author": {"login": "bob"},
                "state": "COMMENTED",
                "body": f"round {i:03}",
            }
        if scene == "history":
            events[-1] = comment(66, "Decision: defer performance work")
        return events
    return [comment(1, "please add a release note")]


def connection(
    nodes: list[Node], size: int, *, after: str = "", before: str = "", reverse: bool = False, total: int | None = None
) -> Node:
    lo = int(after[1:]) + 1 if after else 0
    hi = int(before[1:]) if before else len(nodes)
    start, end = (max(lo, hi - size), hi) if reverse else (lo, min(hi, lo + size))
    return {
        "nodes": nodes[start:end],
        "totalCount": len(nodes) if total is None else total,
        "filteredCount": hi - lo,
        "pageCount": end - start,
        "pageInfo": {
            "hasNextPage": end < len(nodes),
            "hasPreviousPage": start > 0,
            "startCursor": f"c{start}" if start < end else None,
            "endCursor": f"c{end - 1}" if start < end else None,
        },
    }


def requested_page(
    query: str, params: dict[str, str], field: str, rows: list[Node], *, total: int | None = None
) -> Node:
    """Honor the connection arguments in the CLI's query, including variables and aliases."""
    match = re.search(rf"\b{field}\(([^)]*)\)", query)
    if not match:
        raise AssertionError(f"missing connection: {field}")
    args = {
        name: params.get(value[1:], "") if value.startswith("$") else value
        for name, value in re.findall(r"\b(first|last|before|after):(\$\w+|\d+)", match[1])
    }
    return connection(
        rows,
        int(args["last"] if "last" in args else args["first"]),
        after=args.get("after", ""),
        before=args.get("before", ""),
        reverse="last" in args,
        total=total,
    )


def checks(scene: str) -> list[Node]:
    def job(name: str, conclusion: str | None, job_id: int, required: bool) -> Node:
        return {
            "__typename": "CheckRun",
            "name": name,
            "status": "COMPLETED" if conclusion else "IN_PROGRESS",
            "conclusion": conclusion,
            "isRequired": required,
            "databaseId": job_id,
            "detailsUrl": f"{URL}/actions/runs/44/job/{job_id}",
        }

    passing = [job(f"green-job-{i}", "SUCCESS", i, False) for i in range(100 if scene == "ci" else 1)]
    if scene == "ci":
        passing.extend([job("linux", "FAILURE", 997, True), job("docs", None, 998, False)])
    return passing


def stack() -> Node:
    entries = [
        {
            "position": i,
            "pullRequest": {
                "number": PR_NUMBER if i == 2 else i * 10,
                "title": f"Layer {i}",
                "headRefOid": HEAD if i == 2 else str(i) * 40,
                "state": "OPEN",
                "isDraft": i == 1,
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "BLOCKED",
                "reviewDecision": "REVIEW_REQUIRED",
                "statusCheckRollup": {"state": "SUCCESS"},
            },
        }
        for i in range(1, 4)
    ]
    return {"number": 50, "size": len(entries), "baseRefName": "main", "entries": entries}


class Replay:
    def __init__(self, scene: str, *, viewer: str = "alice") -> None:
        self.viewer = viewer
        self.calls: list[str] = []
        self.scene = scene
        self.events = history(scene)
        n_threads = {"history": 15, "many": 105, "deep": 1, "diff": 1, "follow": 1}.get(scene, 0)
        self.threads = [thread(i, scene) for i in range(1, n_threads + 1)]
        self.pr: Node = {
            "id": f"PR_{PR_NUMBER:03}",
            "number": PR_NUMBER,
            "title": "Clamp offsets",
            "author": {"login": "alice"},
            "repository": {"nameWithOwner": REPO},
            "url": PR_URL,
            "body": "Bound the offset for empty batches.",
            "updatedAt": "2026-08-09T12:00:00Z",
            "state": "MERGED" if scene == "closed" else "OPEN",
            "merged": scene == "closed",
            "isDraft": False,
            "changedFiles": 1,
            "labels": [],
            "headRefOid": HEAD,
            "baseRefName": "layer-1" if scene == "stack" else "main",
            "headRefName": "fix/offset",
            "headRepository": {"nameWithOwner": REPO},
            "mergeStateStatus": {"unknown": "UNKNOWN", "conflict": "DIRTY"}.get(scene, "CLEAN"),
            "mergeable": {"unknown": "UNKNOWN", "conflict": "CONFLICTING"}.get(scene, "MERGEABLE"),
            "reviewDecision": "APPROVED",
            "stack": stack() if scene == "stack" else None,
            "stackEntry": {"position": 2} if scene == "stack" else None,
        }
        self.issue: Node = {
            "number": ISSUE_NUMBER,
            "title": "Boundary crash",
            "url": ISSUE_URL,
            "author": {"login": "alice"},
            "body": "Observed a crash with an empty batch.",
            "state": "OPEN",
            "updatedAt": self.pr["updatedAt"],
        }

    def __call__(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        # No real subprocess is executed, even on an unexpected request.
        self.calls.append(" ".join(cmd[:3]))
        if len(self.calls) > 80:
            raise AssertionError("read did not terminate")
        if cmd[:3] == ["gh", "api", "graphql"]:
            params = dict(arg.split("=", 1) for arg in cmd[3:] if "=" in arg)
            payload = self.graphql(params.pop("query"), params)
        elif cmd == ["gh", "api", "user"]:
            payload = {"login": self.viewer}
        elif cmd[:3] in (["gh", "pr", "view"], ["gh", "issue", "view"]):
            data = self.pr if cmd[1] == "pr" else self.issue
            payload = {key: data.get(key) for key in cmd[cmd.index("--json") + 1].split(",")}
        elif cmd[:2] == ["gh", "api"] and cmd[2].startswith(f"repos/{REPO}/pulls/{PR_NUMBER}/files?"):
            payload = [{"filename": "src/lib.py", "status": "modified", "additions": 1, "deletions": 1, "patch": PATCH}]
        elif cmd[:2] == ["gh", "api"] and cmd[2].startswith(f"repos/{REPO}/pulls/comments/"):
            node = self.node("PRRC_" + cmd[2].split("/")[-1])
            assert node
            payload = {"node_id": node["id"], "html_url": node["url"]}
        elif cmd[:2] == ["gh", "api"] and cmd[2].startswith(f"repos/{REPO}/issues/comments/"):
            node = self.node(f"IC_{int(cmd[2].split('/')[-1]):03}")
            assert node
            payload = {"node_id": node["id"], "html_url": node["url"]}
        elif cmd[:2] == ["gh", "api"] and cmd[2].startswith(f"repos/{REPO}/pulls/{PR_NUMBER}/reviews/"):
            number = int(cmd[2].split("/")[-1])
            payload = {"node_id": f"PRR_{number:03}", "html_url": f"{PR_URL}#pullrequestreview-{number}"}
        else:
            raise AssertionError(f"unexpected command: {cmd[:3]}")
        return subprocess.CompletedProcess(cmd, 0, json.dumps(payload, ensure_ascii=False), "")

    def graphql(self, query: str, params: dict[str, str]) -> Node:
        if not query.lstrip().startswith("query") or "mutation" in query:
            raise AssertionError("only read queries are allowed")
        query = re.sub(r"\s*([:()])\s*", r"\1", query)

        def read_node(node_id: str) -> Node | None:
            node = self.node(node_id, params.get("after", ""))
            if node and "comments" in node and "comments(" in query:
                return {**node, "comments": requested_page(query, params, "comments", node["comments"])}
            return node

        if match := re.search(r"\bnode\(id:\$(\w+)", query):
            return {"data": {"node": read_node(params[match[1]])}}
        if match := re.search(r"\bnodes\(ids:\[([^\]]*)\]", query):
            keys = re.findall(r"\$(\w+)", match[1])
            return {"data": {"nodes": [read_node(params[key]) for key in keys]}}
        if "ref(qualifiedName:" in query:
            return {"data": {"repository": {"ref": None}}}
        pr = self.pr.copy()
        issue = self.issue.copy()
        if "labels(" in query:
            pr["labels"] = requested_page(query, params, "labels", pr["labels"])
        if "headRef{" in query:
            pr["headRef"] = None if pr["merged"] else {"name": pr["headRefName"]}
        if "timelineItems(" in query:
            target = issue if "issue(number:" in query else pr
            total = {"overlap": 12, "history": 94}.get(self.scene, len(self.events))
            target["timelineItems"] = requested_page(query, params, "timelineItems", self.events, total=total)
        elif "reviewThreads(" in query:
            page = requested_page(query, params, "reviewThreads", self.threads)
            aliases = re.findall(r"\b(?:(\w+):)?comments\(", query)
            nodes = []
            for row in page["nodes"]:
                node = row.copy()
                messages = node.pop("comments")
                for alias in aliases:
                    field = f"{alias}:comments" if alias else "comments"
                    node[alias or "comments"] = requested_page(query, params, field, messages)
                nodes.append(node)
            page["nodes"] = nodes
            pr["reviewThreads"] = page
        elif "contexts(" in query:
            rollup = {"contexts": requested_page(query, params, "contexts", checks(self.scene))}
            pr["commits"] = {"nodes": [{"commit": {"oid": HEAD, "statusCheckRollup": rollup}}]}
        elif "entries(" in query:
            if data := pr["stack"]:
                pr["stack"] = {**data, "entries": requested_page(query, params, "entries", data["entries"])}
        elif "headRefName" not in query:
            raise AssertionError(f"unexpected query: {query[:120]}")
        return {
            "data": {
                "repository": {
                    "pullRequest": pr,
                    "issue": issue,
                    "mergeCommitAllowed": True,
                    "squashMergeAllowed": True,
                }
            }
        }

    def node(self, node_id: str, after: str = "") -> Node | None:
        matches = []
        for row in self.threads:
            if row["id"] == node_id:
                return {**row, "pullRequest": self.pr}
            for i, message in enumerate(row["comments"]):
                root = {"id": row["comments"][0]["id"]} if i else None
                if message["id"] == node_id:
                    return {**message, "pullRequest": self.pr, "replyTo": root}
                if message["pullRequestReview"]["id"] == node_id:
                    matches.append({**message, "replyTo": root})
        event = next((event for event in self.events if event["id"] == node_id), None)
        if event and event["__typename"] == "PullRequestReview":
            number = int(node_id.split("_")[-1])
            return {
                **event,
                "url": f"{PR_URL}#pullrequestreview-{number}",
                "pullRequest": self.pr,
                "comments": matches,
            }
        return event
